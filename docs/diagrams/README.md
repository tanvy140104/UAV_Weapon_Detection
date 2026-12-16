# Bộ UML gốc của đề tài

Thư mục `original/images` giữ nguyên 12 sơ đồ PNG và các bản SVG có sẵn trong bộ thiết kế ban đầu: 2 High-Level, 2 Use Case, 2 Class, 2 Sequence, 2 Activity và 2 State. `original/plantuml` chứa 12 tệp mã nguồn tương ứng. `manifest.json` ghi SHA256 của các bản sao.

Cả 12 sơ đồ được đưa vào báo cáo cuối. Khi đối chiếu với chương trình hoàn thành:

- PostgreSQL thay SQLite trong sơ đồ cũ.
- Lớp nhận diện bổ sung `gun` bên cạnh `knife`, `stick`.
- Các trách nhiệm được triển khai thành API/service của FastAPI; tên lớp thiết kế không nhất thiết là tên lớp Python.
- Trạng thái phiên thực tế là `STOPPED`, `RUNNING`, `ERROR`. Các bước connecting/stopping là thao tác trong xử lý; không có vòng reconnect tự động như thiết kế ban đầu.
- `NEW`, `CONFIRMED`, `FALSE_POSITIVE` được giữ; ứng dụng có thao tác đặt lại về `NEW`.
- Webcam/video mô phỏng nguồn UAV; đăng nhập, phân quyền và Caddy/Cloudflare được bổ sung trong phiên bản cuối.

Sơ đồ đồng bộ với backend hiện tại ở [BACKEND_DESIGN.md](../BACKEND_DESIGN.md). Ảnh gốc được giữ để bảo toàn hồ sơ thiết kế; không dùng nội dung dự kiến trong sơ đồ cũ để khẳng định chức năng chưa triển khai.
