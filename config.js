/* =====================================================================
   GLK Parts – cấu hình QUẢNG CÁO / LINK TIẾP THỊ
   Để trống = không hiện. Sửa xong: chạy lại  python build_site.py  rồi tải
   data/config.js (hoặc config.js nếu repo để file phẳng) lên GitHub.
   ===================================================================== */
window.SITE_CONFIG = {

  /* ---- 0. GIÁ TRỰC TIẾP trên bản online: địa chỉ Cloudflare Worker (file cloudflare/worker.js, xem README)
     vd "https://glk-price.tenban.workers.dev". Để trống = chỉ dùng giá lưu sẵn trong prices.js. */
  price_api: "https://glk-price.quyentv.workers.dev",

  /* ---- 1. QUẢNG CÁO Google AdSense (chỉ hiện trên bản online, không hiện khi chạy trên máy) ----
     Đăng ký https://adsense.google.com -> thêm trang -> được duyệt -> Quảng cáo -> Theo đơn vị quảng cáo
     -> tạo 2 "Quảng cáo hiển thị hình ảnh", lấy số data-ad-slot của từng cái. */
  ads: {
    adsense_client: "",  // "ca-pub-1234567890123456"
    slot_side: "",       // đơn vị quảng cáo cuối cột danh mục bên trái, vd "1234567890"
    slot_window: ""      // đơn vị quảng cáo cuối cửa sổ linh kiện
  },

  /* ---- 2. LINK TIẾP THỊ kfzteile24 (hoa hồng khi người dùng mua qua link) ----
     Mọi link kfzteile24 trên trang sẽ đi qua link này. Hai dạng:
       - mẫu có {url}:  "https://www.awin1.com/cread.php?awinmid=XXXX&awinaffid=YYYY&ued={url}"
       - tham số nối thêm: "partnerid=abc123" */
  affiliate: {
    kfzteile24: ""
  }
};
