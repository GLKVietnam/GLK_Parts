/* =====================================================================
   GLK Parts – cấu hình ỦNG HỘ / QUẢNG CÁO / LINK TIẾP THỊ
   Để trống = không hiện. Sửa xong: chạy lại  python build_site.py  rồi tải
   data/config.js (hoặc config.js nếu repo để file phẳng) lên GitHub.
   ===================================================================== */
window.SITE_CONFIG = {

  /* ---- 1. NHẬN ỦNG HỘ: nút "♥ Ủng hộ" ở đầu trang + dòng mời cuối cửa sổ linh kiện ---- */
  donate: {
    vietqr: {
      bank: "",          // mã ngân hàng VietQR: VCB, MB, TCB, ACB, BIDV, ICB (VietinBank), VBA (Agribank), TPB, VPB, STB...
      bank_label: "",    // tên hiển thị, vd "Vietcombank" (để trống = dùng mã ở trên)
      account: "",       // số tài khoản
      name: ""           // tên chủ tài khoản, KHÔNG DẤU, vd "NGUYEN VAN A"
    },
    momo: "",            // số điện thoại MoMo, hoặc link https://me.momo.vn/...
    links: [             // nút khác (PayPal, Buy Me a Coffee, Ko-fi...). Bỏ trống url = không hiện
      { label: "PayPal", url: "" },          // vd https://paypal.me/tenban
      { label: "Buy Me a Coffee", url: "" }  // vd https://buymeacoffee.com/tenban
    ],
    note: "Ung ho GLK Parts",   // nội dung chuyển khoản điền sẵn trong mã QR
    message_vi: "",      // lời nhắn riêng trong hộp ủng hộ (để trống = câu mặc định)
    message_en: ""
  },

  /* ---- 2. QUẢNG CÁO Google AdSense (chỉ hiện trên bản online, không hiện khi chạy trên máy) ----
     Đăng ký https://adsense.google.com -> thêm trang -> được duyệt -> Quảng cáo -> Theo đơn vị quảng cáo
     -> tạo 2 "Quảng cáo hiển thị hình ảnh", lấy số data-ad-slot của từng cái. */
  ads: {
    adsense_client: "",  // "ca-pub-1234567890123456"
    slot_side: "",       // đơn vị quảng cáo cuối cột danh mục bên trái, vd "1234567890"
    slot_window: ""      // đơn vị quảng cáo cuối cửa sổ linh kiện
  },

  /* ---- 3. LINK TIẾP THỊ kfzteile24 (hoa hồng khi người dùng mua qua link) ----
     Mọi link kfzteile24 trên trang sẽ đi qua link này. Hai dạng:
       - mẫu có {url}:  "https://www.awin1.com/cread.php?awinmid=XXXX&awinaffid=YYYY&ued={url}"
       - tham số nối thêm: "partnerid=abc123" */
  affiliate: {
    kfzteile24: ""
  }
};
