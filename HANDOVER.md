# Bàn giao đồ án – 16/12/2026

Dự án đã hoàn thành trong phạm vi môn Công nghệ phần mềm. Bản bàn giao có quản lý phiên, giám sát webcam/video, nhận diện dao/gậy/súng, lưu lịch sử và ảnh, duyệt cảnh báo, đăng nhập/phân quyền và triển khai HTTPS qua Caddy + Cloudflare Tunnel.

## Hồ sơ cần đọc

- [Báo cáo cuối – Word](docs/Bao_cao_cuoi_cung_UAV_Weapon_Detection_16-12-2026.docx) · [PDF](docs/Bao_cao_cuoi_cung_UAV_Weapon_Detection_16-12-2026.pdf).
- [Tài liệu học và bảo vệ của Nguyễn Tấn Vỹ](docs/Kien_thuc_bao_cao_Nguyen_Tan_Vy_16-12-2026.docx).
- [Thiết kế backend](docs/BACKEND_DESIGN.md), [kiểm thử](docs/BACKEND_TESTING.md), [bộ UML gốc](docs/diagrams/README.md).
- [Minh chứng nghiệm thu thực tế](docs/evidence/acceptance/README.md) và [56 bài kiểm thử chốt](docs/evidence/final_tests/summary.json).

Phân công cuối: **Nguyễn Tấn Vỹ 35% – Nguyễn Đức Trúc 34% – Phạm Hoài An 31%**. Phần triển khai Caddy/Cloudflare thuộc Nguyễn Đức Trúc.

## Nhận mã nguồn và chạy trên máy khác

Clone nhánh `main` của `https://github.com/tanvy140104/UAV_Weapon_Detection`. Cần Python 3.12, PostgreSQL và Windows nếu muốn dùng các script triển khai/kiểm thử Edge hiện tại.

Tạo `.venv`, cài `requirements.txt`, cấu hình `.env` riêng từ `.env.example` để chạy local. PostgreSQL cần database/user phù hợp; thông tin tạo được ghi trong README. Sau đó chạy `backend.database.init_pg`, tạo tài khoản Web bằng `manage_users.py` và chạy `run_backend_pg.py`. Xem [hướng dẫn cài đặt đầy đủ](README.md#cài-trên-máy-mới).

Kho mã có sẵn model đang dùng ở `models/trained/gks_field_ft_10e/weights/best.pt`, video mẫu, mã huấn luyện/đánh giá và các kết quả nhỏ. Dataset huấn luyện đầy đủ được giữ trên máy nhóm, không nằm trong bản clone; chạy ứng dụng bằng trọng số hiện có không cần dataset.

Đối với máy Windows đang triển khai: `.env` là production, backend ở `127.0.0.1:8003`, Caddy ở `127.0.0.1:8080`, dịch vụ `Cloudflared` đã cài trên Windows. Kiểm tra dịch vụ trước khi chạy thêm tunnel. Cấu hình dịch vụ và quyền quản lý tài khoản Cloudflare nằm trên máy/tài khoản vận hành, không được sao chép từ GitHub. Máy mới cần cấu hình tunnel riêng qua README.

Không commit `.env`, mật khẩu, token, credentials JSON, cơ sở dữ liệu hoặc toàn bộ thư mục ảnh vận hành. Chỉ ba ảnh đã chọn để báo cáo được đưa vào `docs/evidence/acceptance`. Dữ liệu thực tế vẫn nằm ở PostgreSQL và `data/evidence` trên máy nhóm.

## Kiểm tra sau khi tiếp nhận

- `check_project.py --ai --database`: kiểm tra môi trường, schema và model thật; truy vấn database chỉ đọc.
- `run_backend_tests.py --browser --real-ai --caddy-bin runtime/tools/caddy.exe`: PostgreSQL tạm, Edge, Caddy và model thật; cần cài `requirements-dev.txt` và có Caddy.
- `verify_deployment.py --url https://uavcnpm.ductruc.site --username admin`: kiểm tra HTTPS và xác thực khi có tài khoản Web; mật khẩu được nhập ẩn.

Lần chốt 16/12/2026: **56/56 bài đạt, 170,110 giây**, 0 lỗi, 0 thất bại, 0 bỏ qua; model thật chạy được. Kiểm tra public xác nhận `/health` và `/login` trả 200, API chưa đăng nhập trả 401. Người vận hành đã xác nhận đăng nhập và tạo phiên trên tên miền.

Ảnh kiểm tra thật gồm dao 67,2%, hình súng trên điện thoại 41,4% và hai vùng hình súng 53,2%/53,7%. Đây là confidence từng dự đoán, không phải accuracy của sản phẩm. Chi tiết và giới hạn nằm trong báo cáo cuối.

## Vận hành và sao lưu

Giữ laptop bật, có mạng, không sleep. Nguồn `0` là webcam của laptop chạy backend. Dừng phiên trên Web trước khi tắt backend; sao lưu PostgreSQL cùng `data/evidence`. Dùng một worker vì quyền sở hữu camera/monitor được quản lý trong tiến trình. Chạy `build_submission.py` để tạo gói ZIP hiện tại không chứa bí mật.

UAV/RTSP vật lý, giám sát nền độc lập với Web, tracking và nâng cao độ chính xác AI là hướng mở rộng sau bản hoàn thành, không phải các bước bắt buộc còn thiếu của lần bàn giao này.
