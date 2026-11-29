"""
Theo dõi giá kfzteile24 mỗi ngày cho các mã trong watchlist.txt, gửi email khi có đợt giảm giá đặc biệt.

    python price_watch.py               # quét 1 lần (Task Scheduler gọi lệnh này mỗi ngày)
    python price_watch.py --test-email  # gửi thử 1 email để kiểm tra cấu hình SMTP
    python price_watch.py --dry-run     # quét, in kết quả, KHÔNG gửi email và KHÔNG ghi lịch sử

"Giảm giá đặc biệt" = giá hôm nay của một sản phẩm (cùng hãng + mã hàng) thấp hơn giá tham chiếu của chính nó
(trung vị các ngày trước trong N ngày gần nhất) ít nhất min_drop_pct % VÀ min_drop_eur €.
Phần "UVP -xx%" kfzteile24 luôn hiển thị (so với giá niêm yết của hãng) KHÔNG được tính là giảm giá.
Lần quét đầu chỉ ghi giá làm mốc. Đã báo một mức giá thì chỉ báo lại khi giá giảm thêm.

Cấu hình: watch_config.json (tạo tự động lần đầu) – người nhận, tài khoản gửi (Gmail + mật khẩu ứng dụng), ngưỡng.
Dữ liệu: data/price_history.json (lịch sử giá), data/watch.log (nhật ký).
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import smtplib
import statistics
import sys
import time
from email.message import EmailMessage

from prices import PriceService

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG_FILE = os.path.join(ROOT, "watch_config.json")
LIST_FILE = os.path.join(ROOT, "watchlist.txt")
HIST_FILE = os.path.join(ROOT, "data", "price_history.json")
LOG_FILE = os.path.join(ROOT, "data", "watch.log")

DEFAULT_CFG = {
    "to": "",
    "ktypnr": "21140",
    "min_drop_pct": 10,
    "min_drop_eur": 2,
    "lookback_days": 30,
    "delay_seconds": 3,
    "smtp": {
        "host": "smtp.gmail.com",
        "port": 465,
        "user": "",
        "password": "",
        "_help": "user = địa chỉ Gmail dùng để gửi; password = MẬT KHẨU ỨNG DỤNG 16 ký tự tạo ở https://myaccount.google.com/apppasswords (cần bật xác minh 2 bước), không phải mật khẩu Gmail"
    }
}


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_cfg():
    """watch_config.json trên máy; trên GitHub Actions lấy người nhận + tài khoản gửi từ biến môi trường (Secrets)."""
    ci = bool(os.environ.get("GITHUB_ACTIONS"))
    if not os.path.exists(CFG_FILE) and not ci:
        with open(CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CFG, f, ensure_ascii=False, indent=2)
        log(f"đã tạo {CFG_FILE} – điền to, smtp.user, smtp.password để gửi được email")
    cfg = json.load(open(CFG_FILE, encoding="utf-8")) if os.path.exists(CFG_FILE) else json.loads(json.dumps(DEFAULT_CFG))
    for k, v in DEFAULT_CFG.items():
        cfg.setdefault(k, v)
    env = os.environ.get
    if env("WATCH_TO"):
        cfg["to"] = env("WATCH_TO").strip()
    if env("WATCH_SMTP_USER"):
        cfg["smtp"]["user"] = env("WATCH_SMTP_USER").strip()
    if env("WATCH_SMTP_PASSWORD"):
        cfg["smtp"]["password"] = env("WATCH_SMTP_PASSWORD").replace(" ", "")
    if not cfg.get("to"):
        cfg["to"] = cfg["smtp"].get("user", "")   # chưa ghi người nhận -> gửi về chính địa chỉ gửi
    return cfg


def load_list():
    if not os.path.exists(LIST_FILE):
        return []
    out = []
    for line in open(LIST_FILE, encoding="utf-8"):
        pn = re.sub(r"\s+", "", line.split("#", 1)[0]).upper()
        if pn and pn not in out:
            out.append(pn)
    return out


def load_hist():
    try:
        return json.load(open(HIST_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return {"parts": {}, "fail_days": 0}


def save_hist(h):
    tmp = HIST_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False, indent=1)
    os.replace(tmp, HIST_FILE)


def send_mail(cfg, subject, text, html_body=None):
    s = cfg["smtp"]
    if not s.get("user") or not s.get("password"):
        log("CHƯA gửi email: thiếu smtp.user / smtp.password trong watch_config.json")
        return False
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, s["user"], cfg["to"]
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    try:
        if int(s.get("port", 465)) == 465:
            with smtplib.SMTP_SSL(s["host"], 465, timeout=30) as m:
                m.login(s["user"], s["password"]); m.send_message(msg)
        else:
            with smtplib.SMTP(s["host"], int(s["port"]), timeout=30) as m:
                m.starttls(); m.login(s["user"], s["password"]); m.send_message(msg)
        log(f"đã gửi email tới {cfg['to']}: {subject}")
        return True
    except Exception as e:
        log(f"LỖI gửi email: {e.__class__.__name__}: {e}")
        return False


def eur(v):
    return f"€{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def check_part(pn, res, hist, cfg, today):
    """Ghi giá hôm nay vào lịch sử, trả về danh sách giảm giá đặc biệt."""
    k = res["sources"].get("kfzteile24") or {}
    if k.get("status") == "error":
        raise RuntimeError(k.get("error") or "lỗi kfzteile24")
    part = hist["parts"].setdefault(pn, {"offers": {}})
    part["last_scan"] = today
    part["search_url"] = k.get("url")
    deals = []
    cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=cfg["lookback_days"])).isoformat()
    for o in k.get("offers") or []:
        key = f"{o.get('brand')}|{o.get('article_no')}"
        e = part["offers"].setdefault(key, {"brand": o.get("brand"), "article_no": o.get("article_no"), "prices": {}})
        e.update(name=o.get("name"), url=o.get("url"), availability=o.get("availability"), uvp_eur=o.get("uvp_eur"), uvp_pct=o.get("uvp_pct"))
        price = float(o["price_eur"])
        before = [p for d, p in e["prices"].items() if cutoff <= d < today]
        e["prices"][today] = price
        e["prices"] = {d: p for d, p in sorted(e["prices"].items())[-120:]}   # giữ ~4 tháng
        if not before:
            continue
        ref = statistics.median(before)
        drop = ref - price
        pct = drop / ref * 100 if ref else 0
        last_alert = e.get("alerted_price")
        if pct >= cfg["min_drop_pct"] and drop >= cfg["min_drop_eur"] and (last_alert is None or price < last_alert - 0.005):
            e["alerted_price"], e["alerted_at"] = price, today
            deals.append({"pn": pn, "brand": o.get("brand"), "article_no": o.get("article_no"), "name": o.get("name"),
                          "price": price, "ref": ref, "pct": pct, "low": min(before + [price]), "days": len(before),
                          "url": o.get("url"), "availability": o.get("availability"), "uvp_eur": o.get("uvp_eur")})
        elif last_alert is not None and price > last_alert * 1.05:
            e.pop("alerted_price", None)   # giá đã lên lại -> lần giảm sau sẽ được báo
    return deals


def deal_mail(deals, cfg):
    deals.sort(key=lambda d: -d["pct"])
    top = deals[0]
    subject = (f"[GLK Parts] Giảm giá {top['pn']} – {top['brand']} -{top['pct']:.0f}% ({eur(top['price'])})"
               + (f" và {len(deals) - 1} sản phẩm khác" if len(deals) > 1 else ""))
    lines = ["Có đợt giảm giá trên kfzteile24 (xe GLK 250 4MATIC, ktypnr " + cfg["ktypnr"] + "):", ""]
    rows = []
    for d in deals:
        lines += [f"- {d['pn']} · {d['brand']} {d['article_no']} · {d['name']}",
                  f"  {eur(d['price'])} (trước đây ~{eur(d['ref'])}, giảm {d['pct']:.0f}%) · {d['availability'] or ''}",
                  f"  {d['url']}", ""]
        rows.append(f"""<tr><td style="padding:8px;border-bottom:1px solid #ddd"><b>{html.escape(d['pn'])}</b><br>
          <span style="color:#555">{html.escape(d['name'] or '')}</span></td>
          <td style="padding:8px;border-bottom:1px solid #ddd"><b>{html.escape(d['brand'] or '')}</b><br>
          <a href="{html.escape(d['url'] or '')}">{html.escape(d['article_no'] or '')}</a></td>
          <td style="padding:8px;border-bottom:1px solid #ddd;text-align:right"><b style="color:#1b7f3b;font-size:16px">{eur(d['price'])}</b><br>
          <s style="color:#888">{eur(d['ref'])}</s></td>
          <td style="padding:8px;border-bottom:1px solid #ddd;text-align:center"><b style="color:#c0392b">-{d['pct']:.0f}%</b></td>
          <td style="padding:8px;border-bottom:1px solid #ddd;color:#555">{html.escape(d['availability'] or '')}</td></tr>""")
    lines += [f"Giá tham chiếu = trung vị giá các ngày trước trong {cfg['lookback_days']} ngày. Giá gồm VAT 19%, chưa gồm phí ship.",
              "Danh sách mã: watchlist.txt · Ngưỡng: watch_config.json"]
    body = f"""<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#222">
      <p>Có đợt giảm giá trên <b>kfzteile24</b> cho mã bạn theo dõi (GLK 250 4MATIC, ktypnr {cfg['ktypnr']}):</p>
      <table style="border-collapse:collapse;font-size:14px"><tr style="background:#f3f5f8;text-align:left">
      <th style="padding:8px">Mã OE</th><th style="padding:8px">Hãng · mã hàng</th><th style="padding:8px;text-align:right">Giá</th>
      <th style="padding:8px">Giảm</th><th style="padding:8px">Giao hàng</th></tr>{''.join(rows)}</table>
      <p style="color:#777;font-size:12px">Giá tham chiếu = trung vị giá các ngày trước trong {cfg['lookback_days']} ngày.
      Giá gồm VAT 19%, chưa gồm phí ship. Danh sách mã: watchlist.txt · Ngưỡng: watch_config.json</p></div>"""
    return subject, "\n".join(lines), body


def main():
    ap = argparse.ArgumentParser(description="Theo dõi giá kfzteile24 và gửi email khi giảm giá")
    ap.add_argument("--test-email", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = load_cfg()
    if a.test_email:
        ok = send_mail(cfg, "[GLK Parts] Email thử – theo dõi giá đang hoạt động",
                       f"Đây là email thử. Mỗi ngày chương trình sẽ quét {len(load_list())} mã trong watchlist.txt "
                       f"và gửi email tới {cfg['to']} khi có đợt giảm giá đặc biệt.")
        sys.exit(0 if ok else 1)

    pns = load_list()
    if not pns:
        log("watchlist.txt trống – không có mã nào để quét"); return
    hist = load_hist()
    today = dt.date.today().isoformat()
    svc = PriceService(os.path.join(ROOT, "data", "prices_cache.json"))
    deals, failed = [], []
    log(f"quét {len(pns)} mã (ktypnr {cfg['ktypnr']})")
    for i, pn in enumerate(pns):
        if i:
            time.sleep(cfg["delay_seconds"])
        try:
            res = svc.lookup(pn, force=True, ktypnr=cfg["ktypnr"])
            d = check_part(pn, res, hist, cfg, today)
            offers = (res["sources"].get("kfzteile24") or {}).get("offers") or []
            low = min((o["price_eur"] for o in offers), default=None)
            log(f"  {pn}: {len(offers)} sản phẩm" + (f", rẻ nhất {eur(low)}" if low is not None else " (không tìm thấy)")
                + (f" – GIẢM GIÁ: " + ", ".join(f"{x['brand']} -{x['pct']:.0f}%" for x in d) if d else ""))
            deals += d
        except Exception as e:
            failed.append(pn)
            log(f"  {pn}: LỖI {e.__class__.__name__}: {e}")

    if a.dry_run:
        log(f"dry-run: {len(deals)} giảm giá, không ghi lịch sử, không gửi email"); return
    # kfzteile24 lỗi cả ngày nhiều lần liên tiếp -> báo 1 lần để biết module không chạy được
    hist["fail_days"] = hist.get("fail_days", 0) + 1 if len(failed) == len(pns) else 0
    if hist["fail_days"] == 3:
        send_mail(cfg, "[GLK Parts] Theo dõi giá: không truy cập được kfzteile24 3 ngày liên tiếp",
                  "Ba lần quét gần nhất đều lỗi. Xem data/watch.log trong thư mục ứng dụng.")
    if deals:
        send_mail(cfg, *deal_mail(deals, cfg))
    hist["last_run"] = time.strftime("%Y-%m-%d %H:%M")
    save_hist(hist)
    log(f"xong: {len(deals)} giảm giá, {len(failed)} mã lỗi")


if __name__ == "__main__":
    main()
