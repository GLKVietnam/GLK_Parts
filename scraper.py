"""
Scraper catcar.info (Mercedes EPC) -> data/catalog.json + data/images/

Cấu trúc trang:
  st=50  : Nhóm phụ tùng (groups)          -> link xuống st=60 (hoặc st=52 = cụm động cơ/hộp số)
  st=60  : Nhóm con (subgroups)            -> link xuống st=70
  st=70  : Danh sách phụ tùng: 1..n trang, mỗi trang 1 ảnh bản vẽ + hotspot + bảng part

Tham số ?l= là base64 của chuỗi "key==value||key==value||...".

Ví dụ:
  python scraper.py                       # cào toàn bộ URL mặc định (tiếng Anh)
  python scraper.py --lang ru             # tiếng Nga (nguyên bản)
  python scraper.py --groups 24 27        # chỉ cào nhóm 24 và 27
  python scraper.py --aggregates          # cào cả cụm Động cơ (M) / Hộp số (GA)
"""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import requests
from bs4 import BeautifulSoup

DEFAULT_URL = (
    "https://catcar.info/mercedes/?l=Y2F0YWxvZz09NjFXICAgfHxjYXRhbG9nMT09NjFXICAgfHx0eXBlPT0yMDR8fHR5cGUxPT0yMDR8fHN1Ym0xPT05Mzd8fHN1Ym0xMT09OTM3fHxhZ2d0eXBlPT1GR3x8YWdndHlwZTE9PUZHfHxtb2RlbD09MjA0LjkzN3x8bW9kZWwxPT0yMDQuOTM3fHxjbGFzcz09MXx8Y291bnRyeT09MUZTfHxkZWxpdmVyeURhdGU9PTIwMTQwMzMxfHx3aGM9PVJMTXx8Y2hhc3NibT09MjA0OTM3fHxjaGFzc19pZGVudD09NVYwMDYyMTh8fGxhc3RSVHlwZT09ZGNleF9kY2V4fHxzdD09NTB8fHN0cz09eyIxMCI6Ilx1MDQxYVx1MDQzMFx1MDQ0Mlx1MDQzNVx1MDQzM1x1MDQzZVx1MDQ0MFx1MDQzOFx1MDQzOCBcdTA0MzBcdTA0MzJcdTA0NDJcdTA0M2UiLCI1MCI6IkdMSyAyNTAgNE1BVElDIFx1MDQxYlx1MDQzNVx1MDQzM1x1MDQzYVx1MDQzZVx1MDQzMlx1MDQzZVx1MDQzOSBcdTA0MzBcL1x1MDQzYyBcLyAoUkxNMjA0OTM3NVYwMDYyMTgpIn0%3D"
)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "cache")
IMAGES = os.path.join(DATA, "images")


# ----------------------------------------------------------------- helpers
def decode_l(url):
    """Giải mã tham số l -> dict."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("l", [""])[0]
    if not q:
        return {}
    raw = base64.b64decode(q + "=" * (-len(q) % 4)).decode("utf-8", "replace")
    out = {}
    for part in raw.split("||"):
        if "==" in part:
            k, v = part.split("==", 1)
            out[k] = v
    return out


def page_key(url):
    """Khoá duy nhất của 1 trang (bỏ 'sts' = chuỗi breadcrumb)."""
    p = decode_l(url)
    p.pop("sts", None)
    return "|".join(f"{k}={p[k]}" for k in sorted(p))


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


class Fetcher:
    def __init__(self, lang, delay, retries=4):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "en,ru;q=0.8"})
        self.lang = lang
        self.delay = delay
        self.retries = retries
        os.makedirs(CACHE, exist_ok=True)

    def html(self, url):
        if self.lang == "en" and "lang=en" not in url:
            url += "&lang=en"
        fn = os.path.join(CACHE, hashlib.md5(url.encode()).hexdigest() + ".html")
        if os.path.exists(fn):
            with open(fn, encoding="utf-8") as f:
                return f.read()
        for i in range(self.retries):
            try:
                time.sleep(self.delay)
                r = self.s.get(url, timeout=60)
                r.raise_for_status()
                r.encoding = "utf-8"
                with open(fn, "w", encoding="utf-8") as f:
                    f.write(r.text)
                return r.text
            except requests.RequestException as e:
                wait = 5 * (i + 1) ** 2
                code = getattr(e.response, "status_code", "")
                print(f"   ! lỗi {e.__class__.__name__} {code}, thử lại sau {wait}s", file=sys.stderr)
                time.sleep(wait)
        raise RuntimeError(f"Không tải được: {url}")

    def image(self, url):
        name = os.path.basename(urllib.parse.urlparse(url).path)
        fn = os.path.join(IMAGES, name)
        if os.path.exists(fn) and os.path.getsize(fn) > 0:
            return "images/" + name
        os.makedirs(IMAGES, exist_ok=True)
        for u in (url, url.replace("http://", "https://", 1)):
            for i in range(self.retries):
                try:
                    r = self.s.get(u, timeout=90)
                    if r.status_code == 404:
                        break
                    r.raise_for_status()
                    with open(fn, "wb") as f:
                        f.write(r.content)
                    return "images/" + name
                except requests.RequestException:
                    time.sleep(2 * (i + 1))
        print(f"   ! không tải được ảnh {url}", file=sys.stderr)
        return None


# ----------------------------------------------------------------- parsers
def content(soup):
    return soup.select_one(".content-left") or soup


def parse_listing(soup):
    """Trang danh sách (nhóm / nhóm con): trả về list các mục con."""
    table = content(soup).find("table", class_="table")
    items = []
    if not table:
        return items
    for tr in table.find_all("tr"):
        tds = tr.find_all("td")
        a = tr.find("a", href=True)
        if not tds or not a:
            continue
        cells = [clean(td.get_text(" ")) for td in tds]
        link_idx = next(i for i, td in enumerate(tds) if td.find("a"))
        items.append({
            "code": cells[0] if link_idx > 0 else "",
            "title": clean(a.get_text(" ")),
            "info": " | ".join(c for c in cells[link_idx + 1:] if c and c != "----"),
            "url": a["href"],
        })
    return items


def parse_parts_page(soup):
    """1 trang bản vẽ: ảnh, hotspot, bảng phụ tùng."""
    c = content(soup)
    wrap = c.find("div", class_="img_wrapper")
    img = wrap.find("img") if wrap else c.find("img", class_="resize")
    hotspots = []
    if wrap:
        for d in wrap.find_all("div", class_="coord"):
            try:
                hotspots.append({
                    "num": d.get("srcnum") or d.get("name"),
                    "x": int(d.get("srcleft")), "y": int(d.get("srctop")),
                    "w": int(d.get("srcwidth")), "h": int(d.get("srcheight")),
                })
            except (TypeError, ValueError):
                pass
    parts = []
    table = c.find("table", class_="hovered")
    if table:
        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) < 5:
                continue
            desc_td = tds[2]
            b = desc_td.find("b")
            name = clean(b.get_text(" ")) if b else ""
            lines = [clean(x) for x in desc_td.get_text("\n").split("\n")]
            lines = [x for x in lines if x]
            if name and lines and lines[0] == name:
                lines = lines[1:]
            lines = [x for x in lines if not re.fullmatch(r"(Footnotes|Сноски):\s*Array", x)]
            pn = clean(tds[1].get_text(" "))
            parts.append({
                "pos": clean(tds[0].get_text(" ")),
                "part_number": pn,
                "pn_norm": re.sub(r"\s+", "", pn),
                "name": name or (lines.pop(0) if lines else ""),
                "info": lines,
                "footnotes": clean(tds[3].get_text(" ")),
                "qty": clean(tds[4].get_text(" ")),
                "version": clean(tds[5].get_text(" ")) if len(tds) > 5 else "",
            })
    return {
        "image_url": img.get("src") if img else None,
        "hotspots": hotspots,
        "parts": parts,
    }


def page_tabs(soup):
    """Các tab 'Trang 1, 2, ...' của trang st=70."""
    c = content(soup)
    tabs = []
    for li in c.select("ul > li[class*=tabs__item]"):
        a = li.find("a", href=True)
        if a:
            tabs.append((clean(a.get_text()), a["href"]))
    return tabs


# ----------------------------------------------------------------- crawler
class Crawler:
    def __init__(self, fetcher, args):
        self.f = fetcher
        self.args = args
        self.seen = set()
        self.n_parts = 0
        self.images = []  # (page_dict, url)
        self.failed = []

    def crawl(self, url, depth=0):
        key = page_key(url)
        if key in self.seen:
            return None
        self.seen.add(key)
        soup = BeautifulSoup(self.f.html(url), "html.parser")
        st = decode_l(url).get("st", "")
        node = {"st": st, "children": [], "pages": []}

        if st == "70" or content(soup).find("table", class_="hovered"):
            # ---- trang phụ tùng
            # Các tab "Trang n" trải trên CẢ nhóm -> chỉ giữ tab thuộc nhóm con hiện tại
            sub = decode_l(url).get("subgrp")
            tabs = [(l, u) for l, u in page_tabs(soup) if decode_l(u).get("subgrp") == sub]
            if not tabs:
                tabs = [("1", url)]
            for i, (label, turl) in enumerate(tabs, 1):
                tsoup = soup if page_key(turl) == key else BeautifulSoup(self.f.html(turl), "html.parser")
                pg = parse_parts_page(tsoup)
                pg["label"] = str(i)
                node["pages"].append(pg)
                self.n_parts += len(pg["parts"])
                if pg["image_url"]:
                    self.images.append((pg, pg["image_url"]))
            print(f"{'  ' * depth}  -> {len(tabs)} trang, "
                  f"{sum(len(p['parts']) for p in node['pages'])} part (tổng {self.n_parts})")
            return node

        # ---- trang danh sách
        for it in parse_listing(soup):
            ist = decode_l(it["url"]).get("st", "")
            if depth == 0:
                if ist == "52" and not self.args.aggregates:
                    print(f"bỏ qua cụm: {it['title']} (dùng --aggregates để cào)")
                    continue
                if self.args.groups and it["code"] not in self.args.groups:
                    continue
            print(f"{'  ' * depth}[{it['code'] or '-'}] {it['title']}", flush=True)
            try:
                child = self.crawl(it["url"], depth + 1)
            except RuntimeError as e:
                print(f"{'  ' * depth}  ! BỎ QUA: {e}", file=sys.stderr)
                self.failed.append(it["title"])
                continue
            if child is None:
                continue
            child.update({k: it[k] for k in ("code", "title", "info")})
            child["source_url"] = it["url"]
            node["children"].append(child)
        return node

    def download_images(self, workers):
        uniq = {}
        for pg, u in self.images:
            uniq.setdefault(u, []).append(pg)
        print(f"\nTải {len(uniq)} ảnh bản vẽ ...")
        done = 0

        def job(u):
            return u, self.f.image(u)

        with ThreadPoolExecutor(workers) as ex:
            for u, local in ex.map(job, uniq):
                done += 1
                for pg in uniq[u]:
                    pg["image"] = local
                if done % 20 == 0:
                    print(f"  {done}/{len(uniq)}")


def main():
    ap = argparse.ArgumentParser(description="Cào part number / mô tả / ảnh từ catcar.info")
    ap.add_argument("url", nargs="?", default=DEFAULT_URL, help="URL trang 'Nhóm phụ tùng'")
    ap.add_argument("--lang", choices=["en", "ru"], default="en")
    ap.add_argument("--groups", nargs="*", help="chỉ cào các mã nhóm này (vd 24 27 32)")
    ap.add_argument("--aggregates", action="store_true", help="cào cả cụm động cơ / hộp số")
    ap.add_argument("--delay", type=float, default=0.4, help="giãn cách giữa các request (giây)")
    ap.add_argument("--no-images", action="store_true", help="không tải ảnh về máy")
    ap.add_argument("--workers", type=int, default=4, help="số luồng tải ảnh")
    ap.add_argument("--vehicle", help="mã xe trong data/vehicles.js (vd glk300, glk220cdi) -> ghi ra data/<mã>/; "
                                      "bỏ trống = data/ (GLK 250)")
    args = ap.parse_args()

    out_dir = os.path.join(DATA, args.vehicle) if args.vehicle else DATA
    os.makedirs(out_dir, exist_ok=True)
    f = Fetcher(args.lang, args.delay)
    cr = Crawler(f, args)

    first = BeautifulSoup(f.html(args.url), "html.parser")
    title = clean(first.title.get_text()) if first.title else ""
    title = re.sub(r"\s*-\s*Catcar\.info$", "", title)
    if args.lang == "en":
        title = title.replace("Легковой а/м", "Passenger car")
    params = decode_l(args.url)

    root = cr.crawl(args.url)
    if not args.no_images:
        cr.download_images(args.workers)

    catalog = {
        "vehicle": title,
        "model": params.get("model"),
        "vin": f"{params.get('whc', '')}{params.get('chassbm', '')}{params.get('chass_ident', '')}",
        "delivery_date": params.get("deliveryDate"),
        "lang": args.lang,
        "source_url": args.url,
        "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_parts": cr.n_parts,
        "groups": root["children"],
    }
    with open(os.path.join(out_dir, "catalog.json"), "w", encoding="utf-8") as fp:
        json.dump(catalog, fp, ensure_ascii=False, indent=1)
    # bản .js để mở index.html trực tiếp bằng file:// (không cần server)
    with open(os.path.join(out_dir, "catalog.js"), "w", encoding="utf-8") as fp:
        fp.write("window.CATALOG = ")
        json.dump(catalog, fp, ensure_ascii=False)
        fp.write(";\n")
    rel = os.path.relpath(out_dir, ROOT).replace(os.sep, "/")
    print(f"\nXong: {cr.n_parts} phụ tùng -> {rel}/catalog.json, {rel}/catalog.js")
    if args.vehicle:
        print(f'Tiếp theo: trong data/vehicles.js đặt "status": "ready" và điền "ktypnr" cho "{args.vehicle}".')
    if cr.failed:
        print(f"{len(cr.failed)} mục lỗi bị bỏ qua (chạy lại script để thử lại, trang đã tải được lưu cache):")
        for t in cr.failed:
            print("  -", t)


if __name__ == "__main__":
    main()
