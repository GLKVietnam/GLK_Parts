# Mercedes-Benz GLK (X204) – Tra cứu phụ tùng

Ba thế hệ: **GLK 300 4MATIC** (cập nhật dữ liệu sau) · **GLK 220 CDI 4MATIC** (cập nhật dữ liệu sau) ·
**GLK 250 4MATIC** (dữ liệu hiện tại). Danh sách xe nằm trong `data/vehicles.js`.

## Cài đặt
```
pip install requests beautifulsoup4 flask
```

## Chạy
Nhấp đúp `run_server.bat` (hoặc `python server.py`) -> tự mở http://127.0.0.1:8000.
Giữ cửa sổ đen đó mở trong lúc tra cứu (đóng = dừng máy chủ giá).

- Thanh trên (logo, chọn xe, tìm kiếm, VIN) **thu gọn** thành 1 dòng mảnh bằng nút ⌃ ở góc phải, kéo thanh nhỏ ở mép dưới
  lên/xuống, hoặc nhấp đúp vào thanh đó; trạng thái được nhớ. Phím `/` đưa con trỏ vào ô tìm kiếm.
- Chọn xe ở đầu trang. Xe chưa có dữ liệu hiển thị hướng dẫn thêm dữ liệu; vẫn tra giá được bằng mã OE.
- Ô tìm kiếm: part number (bỏ qua khoảng trắng) hoặc tên phụ tùng tiếng Việt/Anh (gõ có dấu hay không dấu đều được).
  Enter mở ngay mã khớp chính xác. Mã OE không có trong catalog -> dòng "Tra trực tiếp mã ...".
- Bấm một linh kiện (dòng kết quả, số trên bản vẽ, dòng trong danh sách) -> cửa sổ chiếm **80% màn hình**:
  kéo thanh tiêu đề để di chuyển, kéo cạnh/góc để đổi kích thước, ⤢ đặt lại 80%, ▢ toàn màn hình, Esc / Back để đóng,
  ← → chuyển số trên bản vẽ.
- Cửa sổ gồm: part number, mô tả, nhóm, số lượng, nơi khác dùng cùng mã, ảnh bản vẽ phóng to, và:
  1. **Giá theo hãng** từ kfzteile24.de (`ktypnr` theo xe, GLK 250 = 21140), xếp từ rẻ đến đắt; quy đổi EUR -> USD theo tỉ giá ECB.
     Cache 24h trong `data/prices_cache.json`.
  2. **Nút "Copy câu hỏi cho AI"** – copy vào clipboard một câu hỏi soạn sẵn (xe, mã OE, tên/mô tả linh kiện, toàn bộ sản phẩm,
     giá, hạn chế lắp đặt; yêu cầu đánh giá từng hãng so với hàng chính hãng Mercedes-Benz, đề xuất nên chọn hãng nào, phương án
     tiết kiệm, lưu ý khi mua). Dán (Ctrl+V) vào AI bạn dùng: ChatGPT, Gemini, Copilot… Chương trình không gọi AI nào, không cần key.
     Chưa có bảng giá cho mã đó thì câu hỏi nhờ AI tự tìm các hãng tương đương mã OE.

API: `/api/price?pn=...&vehicle=glk250`

## Thêm dữ liệu GLK 300 / GLK 220 CDI
```
python scraper.py "<URL trang 'Nhóm phụ tùng' của xe trên catcar.info>" --vehicle glk300
python scraper.py "<URL ...>" --vehicle glk220cdi
```
-> `data/<mã xe>/catalog.json|.js` (ảnh dùng chung `data/images/`). Sau đó trong `data/vehicles.js` đặt
`"status": "ready"` và điền `"ktypnr"` (mã xe trên kfzteile24: chọn xe trên kfzteile24.de, số nằm trong URL `?ktypnr=`).
Bản dịch tiếng Việt `data/catalog_vi.js` dùng chung; tên mới chưa có trong bản dịch sẽ hiện tiếng Anh
(xem `i18n/build_vi.py`).

## Cào dữ liệu (chi tiết)
```
python scraper.py                  # GLK 250 (URL mặc định), tiếng Anh
python scraper.py --lang ru        # tiếng Nga (nguyên bản)
python scraper.py --groups 24 27   # chỉ một số nhóm
python scraper.py --aggregates     # thêm cụm Động cơ (M) và Hộp số tự động (GA)
```
`data/cache/` giữ HTML đã tải (chạy lại không tải lại; xoá thư mục để cập nhật).

## Kiểm thử
```
python tests/test_prices.py        # quy tắc lọc/xếp giá
python tests/test_ui.py            # trình duyệt thật (Playwright + Edge)
```
