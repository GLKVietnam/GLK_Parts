/* Danh sách xe (thế hệ GLK X204). Dùng chung cho index.html (file://) và server.py (đọc phần JSON trong [ ]).
   Thêm dữ liệu cho xe "pending":
     python scraper.py "<URL trang 'Nhóm phụ tùng' của xe trên catcar.info>" --vehicle glk300
   -> data/glk300/catalog.js, rồi đổi "status" thành "ready" và điền "ktypnr" (mã xe trên kfzteile24,
      xem trong URL https://www.kfzteile24.de/?ktypnr=... sau khi chọn xe trên trang đó). */
window.VEHICLES = [
  {
    "id": "glk300",
    "name": "GLK 300 4MATIC",
    "engine": {"vi": "V6 3.0 L xăng", "en": "V6 3.0 L petrol"},
    "ktypnr": null,
    "catalog": "data/glk300/catalog.js",
    "catalog_vi": "data/catalog_vi.js",
    "status": "pending"
  },
  {
    "id": "glk220cdi",
    "name": "GLK 220 CDI 4MATIC",
    "engine": {"vi": "OM651 · 2.1 L diesel", "en": "OM651 · 2.1 L diesel"},
    "ktypnr": null,
    "catalog": "data/glk220cdi/catalog.js",
    "catalog_vi": "data/catalog_vi.js",
    "status": "pending"
  },
  {
    "id": "glk250",
    "name": "GLK 250 4MATIC",
    "engine": {"vi": "M274 · 2.0 L xăng tăng áp", "en": "M274 · 2.0 L turbo petrol"},
    "ktypnr": "21140",
    "catalog": "data/catalog.js",
    "catalog_vi": "data/catalog_vi.js",
    "status": "ready",
    "default": true
  }
];
