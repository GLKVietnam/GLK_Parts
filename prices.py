"""
Tra giá tham chiếu cho một part number Mercedes (mã OE) từ các shop phụ tùng Đức,
quy đổi sang USD và chọn sản phẩm tối ưu.

- kfzteile24.de : tìm theo mã OE, lọc theo xe (ktypnr) -> danh sách sản phẩm thay thế + giá EUR (gồm 19% VAT)
- autodoc.de    : trang được bảo vệ bởi Cloudflare, không cho truy cập tự động -> chỉ trả về link tìm kiếm
                  để người dùng tự mở trong trình duyệt. (Không vượt rào chống bot.)
"""
import base64
import json
import os
import re
import threading
import time

import requests
from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
K24 = "https://www.kfzteile24.de"
CACHE_TTL = 24 * 3600
FX_TTL = 12 * 3600

# ------------------------------------------------------------------ chỉ số chất lượng
# Ước tính chất lượng của từng hãng, tính theo % so với phụ tùng chính hãng Mercedes-Benz (= 100).
# kfzteile24 không công bố điểm chất lượng. Bảng này dựa trên việc hãng có phải nhà cung cấp
# OE (sản xuất hàng lắp ráp ban đầu cho Mercedes/các hãng xe châu Âu) và uy tín chung trên thị trường.
#   ≥ 95 : hàng chính hãng hoặc nhà cung cấp OE (cùng nhà máy, khác bao bì)
#   90–94: aftermarket cao cấp, chất lượng tương đương OE
#   80–89: tầm trung
#   < 80 : phổ thông / giá rẻ
QUALITY_MIN = 90          # ngưỡng "tương đương hoặc ≥ 90% hàng gốc"
QUALITY_UNKNOWN = 75      # hãng chưa có trong bảng
QUALITY = {
    # chính hãng
    "MERCEDES-BENZ": 100, "MERCEDES": 100,
    # nhà cung cấp OE
    "BOSCH": 96, "LEMFÖRDER": 96, "SACHS": 96, "ZF": 96, "BILSTEIN": 96, "MAHLE": 96, "MAHLE ORIGINAL": 96,
    "MANN-FILTER": 96, "HELLA": 95, "BEHR": 95, "BEHR HELLA SERVICE": 95, "VALEO": 95, "ATE": 96, "BREMBO": 95,
    "TRW": 95, "CONTINENTAL": 95, "CONTITECH": 95, "CONTINENTAL - CONTITECH": 95, "SKF": 95, "INA": 96,
    "SCHAEFFLER INA": 96, "LUK": 96, "SCHAEFFLER LUK": 96, "FAG": 95, "SCHAEFFLER FAG": 95, "NGK": 96,
    "DENSO": 95, "PIERBURG": 95, "CORTECO": 95, "ELRING": 95, "VICTOR REINZ": 95, "REINZ": 95, "TEXTAR": 95,
    "BOGE": 95, "HENGST FILTER": 95, "KNECHT": 95, "VDO": 95, "OSRAM": 96, "PHILIPS": 95, "MAGNETI MARELLI": 92,
    # aftermarket cao cấp
    "FEBI": 90, "FEBI BILSTEIN": 90, "MEYLE-HD": 90, "ZIMMERMANN": 92, "PAGID": 92, "KYB": 92, "MONROE": 91,
    "GATES": 92, "DAYCO": 91, "NISSENS": 90, "DELPHI": 90, "WAHLER": 91, "ARNOTT": 90,
    # tầm trung
    "SWAG": 85, "TOPRAN": 82, "HANS PRIES": 82, "TRUCKTEC AUTOMOTIVE": 85, "HERTH+BUSS ELPARTS": 85,
    "HERTH+BUSS JAKOPARTS": 85, "NRF": 86, "LUCAS": 86, "METZGER": 85, "VEMO": 85, "VAICO": 85, "OPTIMAL": 82,
    "MEYLE": 82, "BLUE PRINT": 84, "DT SPARE PARTS": 82, "QUINTON HAZELL": 80, "MEAT & DORIA": 80,
    # phổ thông / giá rẻ
    "JP GROUP": 76, "MAPCO": 76, "SIDAT": 76, "SPIDAN": 76, "TEDGUM": 76, "GH": 75, "FEBEST": 75, "JAPKO": 72,
    "KAMOKA": 72, "GSP": 72, "AS-PL": 72, "MAXGEAR": 72, "DENCKERMANN": 72, "HC-CARGO": 72, "BV PSH": 70,
    "ELSTOCK": 70, "FRIESEN": 70, "MASTER-SPORT": 70, "F.BECKER": 70, "ORIGINAL IMPERIUM": 68, "EUROTEC": 66,
    "RIDEX": 65, "STARK": 65, "OE_GERMANY": 65, "AKUSAN": 65, "NTY": 65, "AUTOTEILEGERMANY": 60,
}
REMAN = re.compile(r"austausch|generalüberholt|reman|instandgesetzt", re.I)


def quality(brand, name=""):
    q = QUALITY.get((brand or "").upper().strip(), QUALITY_UNKNOWN)
    if REMAN.search(name or ""):
        q -= 5  # hàng phục hồi (đổi cũ lấy mới) thấp hơn hàng mới cùng hãng
    return q


def tier(q):
    """1: chính hãng/nhà cung cấp OE · 2: aftermarket cao cấp · 3: tầm trung · 4: phổ thông"""
    return 1 if q >= 95 else 2 if q >= QUALITY_MIN else 3 if q >= 80 else 4


def avail_info(code, text):
    """Trả về (số ngày giao ước tính, hệ số phạt)."""
    t = (text or "").lower()
    if code == "availability11" or "sofort" in t:
        return 1, 1.0
    m = re.search(r"(\d+)\s*-\s*(\d+)\s*werktag", t)
    if m:
        return int(m.group(2)), 1.0 if int(m.group(2)) <= 4 else 1.04
    m = re.search(r"(\d+)\s*-\s*(\d+)\s*woche", t)
    if m:
        return int(m.group(2)) * 7, 1.10
    return 14, 1.08


class PriceService:
    def __init__(self, cache_file, ktypnr="21140"):
        self.cache_file = cache_file
        self.ktypnr = ktypnr
        self.lock = threading.Lock()      # 1 request tới shop tại một thời điểm
        self.cache_lock = threading.Lock()
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "de-DE,de;q=0.9,en;q=0.6"})
        self._fx = None
        try:
            with open(cache_file, encoding="utf-8") as f:
                self.cache = json.load(f)
        except (OSError, ValueError):
            self.cache = {}

    # ------------------------------------------------------------ tỉ giá
    def eur_usd(self):
        if self._fx and time.time() - self._fx["t"] < FX_TTL:
            return self._fx
        try:
            r = self.s.get("https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD", timeout=15)
            j = r.json()
            self._fx = {"rate": float(j["rates"]["USD"]), "date": j.get("date"), "source": "ECB (frankfurter.dev)", "t": time.time()}
        except Exception:
            if not self._fx:
                self._fx = {"rate": 1.08, "date": None, "source": "ước tính (không lấy được tỉ giá)", "t": time.time() - FX_TTL + 600}
        return self._fx

    # ------------------------------------------------------------ kfzteile24
    @staticmethod
    def search_url(query, ktypnr):
        # ktypnr rỗng (xe chưa cấu hình) -> tìm theo mã OE, không lọc theo xe
        return f"{K24}/artikelsuche?{'ktypnr=' + str(ktypnr) + '&' if ktypnr else ''}search={requests.utils.quote(query)}"

    def _k24_search(self, query, ktypnr):
        url = self.search_url(query, ktypnr)
        for attempt in range(2):   # tối đa ~45 s để trang web không phải chờ quá lâu
            try:
                with self.lock:
                    r = self.s.get(url, timeout=20)
                    time.sleep(0.3)
                r.raise_for_status()
                break
            except requests.RequestException:
                if attempt == 1:
                    raise
                time.sleep(2)
        soup = BeautifulSoup(r.text, "html.parser")
        offers = []
        for a in soup.select("div.art-article"):
            raw = a.get("data-gtm-ecommerce-product")
            if not raw:
                continue
            try:
                j = json.loads(raw)
                price = float(j.get("price"))
            except (ValueError, TypeError):
                continue
            crit = " | ".join(re.sub(r"\s+", " ", x.get_text(" ")).strip() for x in a.select(".art-vehicleCriteria"))
            av = a.select_one(".articleAvailability")
            av_code = next((c for c in (av.get("class") or []) if c.startswith("availability")), "") if av else ""
            av_text = ""
            if av:
                for sp in av.find_all("span"):
                    t = sp.get_text(" ", strip=True)
                    if t and t != "\xa0" and "hidden" not in (sp.get("class") or []):
                        av_text = t
                        break
                if not av_text:
                    av_text = re.sub(r"\s+", " ", av.get_text(" ")).strip()
            link = None
            nm = a.select_one(".art-name [data-base64]")
            if nm:
                try:
                    link = K24 + base64.b64decode(nm["data-base64"]).decode()
                except Exception:
                    pass
            img = a.select_one(".art-thumbnail img")
            days, pen = avail_info(av_code, av_text)
            # giá niêm yết của hãng (UVP) và % thấp hơn UVP – kfzteile24 hiện thường xuyên, không phải đợt giảm giá
            uvp = uvp_pct = None
            u = a.select_one(".art-uvp")
            if u:
                g = u.select_one(".priceTypeGross")
                try:
                    uvp = float(g.get_text(strip=True).replace(".", "").replace(",", ".")) if g else None
                except ValueError:
                    uvp = None
                m = re.search(r"-\s*(\d+)\s*%", u.get_text(" "))
                uvp_pct = int(m.group(1)) if m else None
            offers.append({
                "shop": "kfzteile24",
                "brand": j.get("brand"),
                "article_no": j.get("nr"),
                "name": j.get("name"),
                "category": j.get("category"),
                "price_eur": price,
                "uvp_eur": uvp,
                "uvp_pct": uvp_pct,
                "fits_vehicle": "mismatch" not in (a.get("class") or []),
                "oe_match": "Original-Ersatzteil-Nummer" in crit,
                "restrictions": re.sub(r"^.*?Fahrzeug:\s*", "", crit.split(" | ", 1)[1]) if " | " in crit else "",
                "availability": av_text,
                "delivery_days": days,
                "_pen": pen,
                "url": link or url,
                "image": img.get("src") if img else None,
            })
        return url, offers

    @staticmethod
    def choose(offers):
        """Lọc sản phẩm liên quan:
        1) chỉ giữ hàng tìm thấy qua mã OE + hợp với xe (nếu có)
        2) chỉ giữ loại hàng (category) phổ biến nhất trong số đó -> loại bỏ phụ kiện liên quan (vd. puly, gioăng)
        Việc xếp hạng / chọn sản phẩm làm ở rank() (chạy lại mỗi lần tra, kể cả khi lấy từ cache).
        """
        if not offers:
            return []
        pool = [o for o in offers if o["oe_match"] and o["fits_vehicle"]] or \
               [o for o in offers if o["oe_match"]] or offers
        cats = {}
        for o in pool:
            cats[o["category"]] = cats.get(o["category"], 0) + 1
        top = max(cats, key=lambda c: (cats[c], -min(o["price_eur"] for o in pool if o["category"] == c)))
        return [o for o in pool if o["category"] == top]

    @staticmethod
    def rank(res):
        """Chọn sản phẩm: chất lượng ≥ QUALITY_MIN% hàng gốc và giá thấp nhất.
        Hòa giá -> giao nhanh hơn -> chất lượng cao hơn.
        Không có sản phẩm nào đạt ngưỡng -> lấy hãng chất lượng cao nhất, rồi rẻ nhất.
        Kèm bảng tóm tắt theo hãng (giá thấp nhất mỗi hãng), xếp chất lượng cao -> thấp."""
        k = res["sources"].get("kfzteile24") or {}
        pool = k.get("offers") or []
        if not pool:
            return res
        for o in pool:
            o.pop("score", None)
            o["quality"] = quality(o.get("brand"), o.get("name"))
            o["tier"] = tier(o["quality"])
            o["delivery_days"] = o.get("delivery_days") or avail_info("", o.get("availability"))[0]
        key_price = lambda o: (o["price_eur"], o["delivery_days"], -o["quality"])
        ok = [o for o in pool if o["quality"] >= QUALITY_MIN]
        if ok:
            best, rule = min(ok, key=key_price), "quality_min"
        else:
            top = max(o["quality"] for o in pool)
            best, rule = min((o for o in pool if o["quality"] == top), key=key_price), "fallback_best_quality"
        cheapest = min(pool, key=key_price)
        brands = {}
        for o in sorted(pool, key=key_price):
            b = brands.setdefault((o.get("brand") or "").upper(), {
                "brand": o.get("brand"), "quality": o["quality"], "tier": o["tier"], "count": 0,
                "min_price_eur": o["price_eur"], "min_price_usd": o.get("price_usd"), "article_no": o.get("article_no"),
                "url": o.get("url"), "availability": o.get("availability"), "delivery_days": o["delivery_days"]})
            b["count"] += 1
            b["quality"] = max(b["quality"], o["quality"])
        pool.sort(key=lambda o: (-o["quality"], o["price_eur"]))
        k.update({
            "offers": pool, "best": best, "cheapest": cheapest, "rule": rule, "quality_min": QUALITY_MIN,
            "brands": sorted(brands.values(), key=lambda b: (-b["quality"], b["min_price_eur"])),
        })
        return res

    # ------------------------------------------------------------ API
    def lookup(self, pn, alt=None, force=False, ktypnr=None):
        """ktypnr=None -> dùng xe mặc định của service; "" -> không lọc theo xe."""
        pn = re.sub(r"\s+", "", pn or "").upper()
        alt = re.sub(r"\s+", "", alt or "").upper() or None
        ktypnr = self.ktypnr if ktypnr is None else (ktypnr or "")
        key = f"{pn}|{alt or ''}|{ktypnr}"
        with self.cache_lock:
            c = self.cache.get(key)
        if c and not force and time.time() - c["t"] < CACHE_TTL:
            res = c["data"]
        else:
            res = self._lookup(pn, alt, ktypnr)
            res["ktypnr"] = ktypnr
            with self.cache_lock:
                self.cache[key] = {"t": time.time(), "data": res}
                try:
                    with open(self.cache_file, "w", encoding="utf-8") as f:
                        json.dump(self.cache, f, ensure_ascii=False)
                except OSError:
                    pass
        fx = self.eur_usd()
        return self.rank(self._with_usd(res, fx))

    def _lookup(self, pn, alt, ktypnr):
        out = {"pn": pn, "fetched_at": time.strftime("%Y-%m-%d %H:%M"), "sources": {}}
        # kfzteile24
        k = {"status": "ok", "searched": []}
        try:
            offers = []
            for q in [pn] + ([alt] if alt and alt != pn else []):
                url, o = self._k24_search(q, ktypnr)
                k["searched"].append(q)
                k["url"] = k.get("url") or url
                for x in o:
                    x["via"] = q
                offers += o
                if any(x["oe_match"] for x in o):
                    break  # có kết quả cho mã chính thì không cần mã thay thế
            # bỏ trùng
            seen, uniq = set(), []
            for o in offers:
                kk = (o["brand"], o["article_no"])
                if kk not in seen:
                    seen.add(kk)
                    uniq.append(o)
            pool = self.choose(uniq)
            k.update({"total_found": len(uniq), "offers": pool})
            if not pool:
                k["status"] = "not_found"
        except requests.RequestException as e:
            k = {"status": "error", "error": f"{e.__class__.__name__}", "url": self.search_url(pn, ktypnr)}
        for o in k.get("offers", []) or []:
            o.pop("_pen", None)
        out["sources"]["kfzteile24"] = k
        # autodoc: Cloudflare -> link để người dùng tự mở
        out["sources"]["autodoc"] = {
            "status": "manual",
            "note": "Autodoc chặn truy cập tự động (Cloudflare). Mở link để xem giá trên trình duyệt.",
            "url": f"https://www.autodoc.de/search?keyword={pn}",
        }
        return out

    @staticmethod
    def _with_usd(res, fx):
        res = json.loads(json.dumps(res))  # copy
        rate = fx["rate"]
        res["fx"] = {"eur_usd": rate, "date": fx.get("date"), "source": fx.get("source")}
        k = res["sources"].get("kfzteile24", {})
        for o in (k.get("offers") or []) + [k.get("best") or {}, k.get("cheapest") or {}]:
            if o.get("price_eur") is not None:
                o["price_usd"] = round(o["price_eur"] * rate, 2)
        return res
