# Nghiệm thu thực tế và HTTPS – 16/12/2026

Bộ minh chứng quan trọng được nhóm chọn để chốt báo cáo:

| Ảnh | Nội dung | Bản ghi |
| --- | --- | --- |
| [knife_67_2.jpg](knife_67_2.jpg) | Dao thật qua webcam; `KNIFE 67.2%` | ID 74, confidence lưu 0,6723 |
| [gun_41_4.jpg](gun_41_4.jpg) | Hình súng trên màn hình điện thoại; `GUN 41.4%` | ID 38, confidence lưu 0,4143 |
| [gun_53_2_53_7.jpg](gun_53_2_53_7.jpg) | Hai vùng hình súng trên điện thoại; `53.2%`, `53.7%` | ID 39, confidence lưu 0,5366 |

Ảnh được sao chép nguyên byte từ ảnh bằng chứng đã lưu, trùng với ba ảnh nhóm cung cấp trong buổi chốt. [image_records.json](image_records.json) ghi nhãn, bbox, đường dẫn nguồn, thời điểm lưu và SHA256. Các ảnh được tạo trong những lần kiểm tra khác nhau; ngày 16/12 là ngày tổng hợp hồ sơ, không gán lại thời điểm chụp của ảnh cũ.

Một ảnh có thể chứa nhiều bbox trong khi backend gom lịch sử theo nhãn/phiên và cooldown. Các số trên là confidence của từng dự đoán; bộ ba ảnh không phải một tập test thống kê. Ảnh súng là hình hiển thị trên màn hình, không phải thử nghiệm súng vật lý. Khung ID 75 của cảnh dao được lưu với nhãn `stick` 46,5%; thông tin này được nêu trong báo cáo để thể hiện giới hạn phân loại.

[public_https.json](public_https.json) xác nhận kết nối HTTPS thật: `/health` và `/login` trả 200, API chưa đăng nhập trả 401, `/web/` chuyển về trang đăng nhập và có HSTS. Kiểm tra này không gửi thông tin đăng nhập hoặc sửa dữ liệu. Trong hướng dẫn demo, người vận hành đã xác nhận đăng nhập và tạo phiên thành công.

[Bộ kiểm thử chốt](../final_tests/summary.json) gồm 56/56 bài đạt và kiểm tra model thật riêng; ảnh Web tự động dùng đầu vào cố định và được phân biệt với ba ảnh thực tế ở đây.
