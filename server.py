"""
Web server cho trình tra cứu phụ tùng GLK + API giá tham chiếu.
(Phân tích hãng bằng AI: trang web mở Gemini của người dùng ở tab mới – server không gọi AI.)

    python server.py              -> mở http://127.0.0.1:8000
    python server.py --port 8080

API:
    /api/price?pn=A0009062003[&alt=...][&vehicle=glk250][&refresh=1]
Danh sách xe + mã ktypnr của kfzteile24: data/vehicles.js
"""
import argparse
import json
import os
import webbrowser

from flask import Flask, jsonify, request, send_from_directory

from prices import PriceService

ROOT = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
svc = None


def load_vehicles():
    with open(os.path.join(ROOT, "data", "vehicles.js"), encoding="utf-8") as f:
        src = f.read()
    src = src[src.index("window.VEHICLES"):]
    return {v["id"]: v for v in json.loads(src[src.index("["):src.rindex("]") + 1])}


VEHICLES = load_vehicles()
DEFAULT_VEHICLE = next((v["id"] for v in VEHICLES.values() if v.get("default")), next(iter(VEHICLES)))


def vehicle():
    return VEHICLES.get(request.args.get("vehicle") or DEFAULT_VEHICLE) or VEHICLES[DEFAULT_VEHICLE]


@app.after_request
def cors(resp):
    # cho phép index.html mở trực tiếp bằng file:// vẫn gọi được API
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


def _price(v):
    pn = request.args.get("pn", "").strip()
    return svc.lookup(pn, request.args.get("alt"), force=request.args.get("refresh") == "1", ktypnr=v.get("ktypnr") or "")


@app.get("/api/price")
def price():
    if not request.args.get("pn", "").strip():
        return jsonify({"error": "thiếu tham số pn"}), 400
    v = vehicle()
    return jsonify(dict(_price(v), vehicle=v["id"]))


@app.get("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.get("/data/<path:p>")
def data(p):
    return send_from_directory(os.path.join(ROOT, "data"), p)


def main():
    global svc
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    svc = PriceService(os.path.join(ROOT, "data", "prices_cache.json"), VEHICLES[DEFAULT_VEHICLE].get("ktypnr") or "")
    url = f"http://{a.host}:{a.port}/"
    print(f"Mở {url}  (Ctrl+C để dừng)")
    if not a.no_browser:
        webbrowser.open(url)
    app.run(host=a.host, port=a.port, threaded=True)


if __name__ == "__main__":
    main()
