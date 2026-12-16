# Kiểm thử backend

## Nghiệm thu cuối ngày 16/12/2026

Chạy lại đầy đủ `run_backend_tests.py --browser --real-ai --caddy-bin runtime/tools/caddy.exe`: **56/56 bài đạt, 170,110 giây**, 0 thất bại, 0 lỗi, 0 bỏ qua. Bước vận hành nạp model thật, kiểm tra thứ tự lớp và suy luận thành công. Bản kết quả chốt: [results.txt](evidence/final_tests/results.txt), [summary.json](evidence/final_tests/summary.json), [preflight.json](evidence/final_tests/preflight.json). Thư mục gốc lần chạy: `runtime/test-runs/20261216_181304_fa5a33ec`.

Tên miền HTTPS đã được kiểm tra trực tiếp: `/health` và `/login` trả 200, `/sessions` và `/api/history` khi chưa đăng nhập trả 401, `/web/` chuyển về trang đăng nhập. Người vận hành xác nhận đăng nhập và tạo phiên thành công trên Web. Xem [kết quả HTTPS](evidence/acceptance/public_https.json).

Ba ảnh kiểm tra thật đã được chọn để bàn giao: dao 67,2%, hình súng trên điện thoại 41,4% và 53,2%/53,7%. Ảnh và bản ghi liên kết nằm trong [hồ sơ nghiệm thu](evidence/acceptance/README.md). Đây là ảnh hoạt động thực tế, tách biệt với frame AI cố định trong bài nghiệm thu Web. Confidence không phải accuracy và ảnh súng trên màn hình không chứng minh nhận diện súng vật lý từ UAV.

Dùng `python -u run_backend_tests.py`; thêm `--browser` để chạy nghiệm thu Web với Edge. Runner tạo PostgreSQL tạm riêng, sử dụng schema thật và các service/API thật. AI và phần cứng camera được thay bằng dữ liệu xác định trong những bài test cần điều khiển đầu vào.

Bản 2.0 bổ sung xác thực bắt buộc. Các test tự tạo tài khoản fixture trong database tạm rồi đăng nhập qua API hoặc giao diện thật; không có cơ chế bỏ qua middleware xác thực.

## Trình tự kiểm thử trên laptop

Mở PowerShell tại thư mục gốc `D:\CNPMpdf\UAV_Weapon_Detection`:

```powershell
.\.venv\Scripts\python.exe check_project.py --ai
.\.venv\Scripts\python.exe -u run_backend_tests.py --browser --real-ai
# Sau khi tải Caddy bằng deploy/download-tools.ps1:
.\.venv\Scripts\python.exe -u run_backend_tests.py --browser --real-ai --caddy-bin runtime/tools/caddy.exe
```

Lệnh thứ nhất kiểm tra thư viện, tệp bắt buộc và model thật. Lệnh thứ hai kiểm thử backend bằng PostgreSQL tạm, thao tác Web bằng Edge ẩn và chạy model thật ở bước kiểm tra vận hành riêng. Không cần cung cấp mật khẩu database demo cho runner. Cần PostgreSQL đã cài trên máy và Microsoft Edge. Có thể chỉ định `--pg-bin "D:\PostgreSQL\18\bin"` nếu runner không tự tìm thấy PostgreSQL.

Kết quả mong đợi:

- Cuối phần unittest có `OK`; không có `FAILED`.
- `summary.json`: `success: true`, `failures: 0`, `errors: 0`, `skipped: 0` khi dùng đủ hai cờ, `real_ai_passed: true`.
- `preflight.json`: toàn bộ kiểm tra có trạng thái `PASS`.
- Có ảnh `web-monitor.png`, `web-evidence.png`, `web-reviewed.png`, `web-false-positive.png`. Ảnh này minh chứng nghiệp vụ với đầu ra AI cố định, không phải thử nghiệm độ chính xác model.
- Có thêm `web-login.png`; luồng Web kiểm tra đăng nhập, đổi mật khẩu, đăng nhập lại, đăng xuất và từ chối truy cập lại khi đã đăng xuất.
- Khi có `--caddy-bin`, `summary.json` phải có `caddy_proxy_requested: true`; luồng trình duyệt đi qua Caddy thật, video dùng SSE.

Nếu PostgreSQL báo `could not create restricted token`, môi trường thực thi đang hạn chế tạo tiến trình. Chạy lại trong PowerShell thông thường trên máy; không sửa mật khẩu hay xóa database đang sử dụng. Nếu có lỗi khác, đọc `initdb.log`, `pg_ctl.log`, `postgres.log` hoặc `browser.log` của đúng lần chạy.

## Ma trận yêu cầu — kiểm thử

| Yêu cầu | Bằng chứng kiểm thử |
| --- | --- |
| Backend/Web/API hoạt động | Health, readiness, Web và OpenAPI trả 200, có request ID |
| Tạo phiên có validation | Từ chối RTSP, camera sai, chuỗi rỗng, đường dẫn ngoài data/videos, trường lạ; không tạo bản ghi |
| Quản lý vòng đời | STOPPED → RUNNING → STOPPED, từ chối chuyển sai trạng thái, 404 phiên không tồn tại |
| Không chạy nguồn lỗi | Video thiếu không chuyển phiên sang RUNNING |
| Liệt kê phiên | Limit/offset và giới hạn tham số |
| Khóa khi cập nhật đồng thời | Hai luồng start có một thành công; bốn luồng ghi cùng sự kiện chỉ lưu một |
| Toàn vẹn phát hiện | Từ chối nhãn sai, NaN, bbox sai; không ghi sau khi stop |
| Lịch sử + ảnh + duyệt cảnh báo | Ghi PostgreSQL, đọc lại JPEG, CONFIRMED/FALSE_POSITIVE/NEW |
| Hoàn tác khi lỗi filesystem | Lưu ảnh thứ hai lỗi: rollback cả batch, dọn ảnh đầu |
| Hoàn tác khi lỗi PostgreSQL | Trigger test gây lỗi sau khi tạo JPEG: DB rollback, ảnh được dọn |
| Tra cứu | Lọc theo phiên/nhãn/thời gian, phân trang, tham số không chèn được SQL |
| Bảo vệ ảnh bằng chứng | 404 ảnh thiếu, 422 ID sai, 400 đường dẫn vượt thư mục evidence |
| Quản lý lỗi | DB lỗi trả 503, không lộ thông tin driver; readiness phản ánh lỗi |
| Giám sát | Lưu frame/bằng chứng, đóng capture và dừng phiên khi ngắt |
| Khôi phục phiên | AI lỗi → ERROR → STOPPED → RUNNING |
| Quyền sở hữu stream | Từ chối mở trùng; token cũ không giải phóng token hiện tại; camera chỉ có một monitor |
| Lỗi trước khi mở stream | Trả lỗi, giải phóng reservation, ghi ERROR |
| Khởi tạo DB | Chạy lặp lại không mất dữ liệu |
| API ảnh | 200 với ảnh hợp lệ, 400 ảnh rỗng/hỏng, 413 quá dung lượng, 415 sai loại, 503 AI lỗi |
| Nghiệm thu Web tùy chọn | Tạo phiên → mở giám sát → lịch sử → dừng → lọc → xem JPEG → xác nhận/đặt lại/nhận diện sai → lọc CONFIRMED/FALSE_POSITIVE; không có exception JavaScript |
| Tách biệt dữ liệu kiểm thử | PostgreSQL tạm và ảnh trong `runtime/test-runs/<run>/browser-artifacts`; ảnh của ứng dụng không bị ghi đè |
| Model thật tùy chọn | `--real-ai`: kiểm tra tên lớp và suy luận một khung video bằng trọng số hiện tại |
| Truy cập chưa đăng nhập | 401 ở API/video/ảnh/docs; Web chuyển hướng về trang đăng nhập; health public |
| Cookie và CSRF | HttpOnly/SameSite; production Secure và __Host-; thiếu/sai token hoặc Origin khác bị từ chối |
| Phân quyền | viewer không thể mở camera, nhận diện ảnh, tạo phiên hoặc sửa cảnh báo |
| Thu hồi phiên | Logout, đổi/đặt lại mật khẩu, disable, hết hạn và idle timeout chặn cookie cũ; stream dừng khi thu hồi |
| Hạn mức đăng nhập | Bộ đếm tài khoản/IP tồn tại qua các đối tượng service, hết cửa sổ mới cho thử lại |
| Origin/proxy | Từ chối hostname giả; không tin X-Forwarded-Host; chỉ chấp nhận IP chuyển tiếp từ proxy đã cấu hình |

## Đọc kết quả

Lần kiểm thử bản triển khai ngày **11/12/2026**, dùng lệnh:

```powershell
.\.venv\Scripts\python.exe -u run_backend_tests.py --browser --real-ai --caddy-bin runtime/tools/caddy.exe
```

| Nội dung | Kết quả |
| --- | --- |
| Backend, xác thực và Web | **56/56 bài đạt**, 0 lỗi, 0 thất bại, 0 bỏ qua; thời gian unittest 163,302 giây |
| Proxy và trình duyệt | Edge chạy qua Caddy 2.11.9 thật; nhận khung video SSE, xem bằng chứng, duyệt cảnh báo, đổi mật khẩu, đăng nhập lại và đăng xuất thành công |
| Model thật | Nạp trọng số hiện tại, kiểm tra thứ tự lớp và suy luận một khung video thành công |
| Công cụ tunnel | cloudflared 2026.12.0 đã tải và kiểm tra phiên bản; chưa kết nối tài khoản Cloudflare |
| Phạm vi | PostgreSQL tạm và proxy local; chưa xác minh DNS, HTTPS public, tunnel thật hoặc webcam vật lý |

Minh chứng bản triển khai: [kết quả 56 bài](evidence/deployment/results.txt), [tổng hợp](evidence/deployment/summary.json), [kiểm tra vận hành](evidence/deployment/preflight.json), [đăng nhập](evidence/deployment/web-login.png), [giám sát](evidence/deployment/web-monitor.png), [bằng chứng](evidence/deployment/web-evidence.png), [xác nhận](evidence/deployment/web-reviewed.png), [nhận diện sai](evidence/deployment/web-false-positive.png). Thư mục lần chạy: `runtime/test-runs/20261211_170828_3b3750d4`.

Mốc trước khi bổ sung đăng nhập, ngày **07/12/2026**, sử dụng lệnh `run_backend_tests.py --browser --real-ai`:

| Nội dung | Kết quả |
| --- | --- |
| Backend và Web | 28 bài đạt; không lỗi, không bỏ qua; thời gian unittest 58,043 giây |
| Model thật | Nạp trọng số, kiểm tra thứ tự lớp và suy luận một khung video thành công |
| PostgreSQL | Schema được kiểm tra trong database tạm riêng; không sử dụng database demo |
| Ảnh kiểm thử | Lưu trong thư mục lần chạy, tách khỏi ảnh sử dụng thật |

Bản minh chứng được giữ trong repository: [kết quả kiểm thử](evidence/results.txt), [tổng hợp](evidence/summary.json), [kiểm tra vận hành](evidence/preflight.json). Thư mục log gốc: `runtime/test-runs/20261207_115435_684441cc`.

Ảnh minh chứng nghiệp vụ với đầu ra AI cố định: [giám sát](evidence/web-monitor.png), [xem ảnh](evidence/web-evidence.png), [xác nhận](evidence/web-reviewed.png), [nhận diện sai](evidence/web-false-positive.png). Đây là kết quả của môi trường kiểm thử, không phải đánh giá độ chính xác model hoặc thử UAV thật.

Mỗi lần chạy lưu `results.txt`, `summary.json`, `postgres.log` và log khởi động trong `runtime/test-runs/<run>/`. Khi chạy `--browser` có thêm `browser.log` và năm ảnh minh chứng; nếu chờ giao diện thất bại có `browser-page.txt`. Với `--real-ai` có thêm `preflight.json`.

Các log exception khi cố ý gây lỗi AI/DB là đầu vào của bài test; kết luận dựa trên kết quả `OK` hoặc `FAILED` ở cuối báo cáo.

Các test đang sử dụng nằm trong `tests/`. Những test thủ công cũ đã được đưa khỏi cây mã đang chạy. Lượt dọn ngày 16/12/2026 xóa archive mã cũ và dữ liệu tạm của các lần test; giữ bản kết quả 56 bài ở `docs/evidence/deployment` và thư mục lần chạy tương ứng. Kết quả lịch sử trong `docs/evidence` vẫn được giữ. Biên bản `docs/cleanup_manifest.json` là thông tin lịch sử, không còn bảo đảm khôi phục từ các đường dẫn archive cũ; xem `docs/cleanup_manifest_20261216.json` cho lượt dọn mới.

## Phần cần kiểm tra trên môi trường demo

- Cập nhật schema của database đang dùng qua `python -m backend.database.init_pg`.
- Chạy launcher bằng tài khoản PostgreSQL thực tế.
- Thử webcam thật, cấp quyền camera và xác nhận chất lượng ảnh.
- Dùng model thật để minh họa tích hợp AI. Test backend không chứng minh độ chính xác nhận diện.

## Kiểm thử thủ công sau khi test tự động đạt

1. Cấu hình `.env` local theo README, bảo đảm PostgreSQL hoạt động. Chạy `.\.venv\Scripts\python.exe -m backend.database.init_pg`, tạo quản trị viên bằng `manage_users.py create-admin --username admin` nếu chưa có, sau đó chạy `check_project.py --ai --database`.
2. Chạy `.\.venv\Scripts\python.exe run_backend_pg.py`; mở `http://127.0.0.1:8003/login` và đăng nhập. Sau đó Web và `/health/ready` phải trả 200. Chưa đăng nhập phải bị chặn. Với production, dùng hostname HTTPS đã cấu hình, không dùng URL HTTP local.
3. Tạo phiên nguồn `data/videos/test.mp4`; bắt đầu thấy RUNNING và video; dừng thấy STOPPED. Video mẫu chỉ kiểm tra truyền hình, có thể không tạo phát hiện.
4. Tạo phiên nguồn `0`, bắt đầu để thử webcam thật. Nếu có phát hiện, kiểm tra khung bao, lịch sử và Xem ảnh; dừng và tải lại trang để xác nhận dữ liệu vẫn còn.
5. Trong lịch sử, thử Xác nhận → lọc Đã xác nhận → Đặt lại → Nhận diện sai → lọc Nhận diện sai. Đọc lại `GET /api/history` trên Swagger để đối chiếu trạng thái lưu trong PostgreSQL.
6. Tạo phiên video `data/videos/absent.mp4`, bắt đầu: phải báo lỗi, phiên giữ STOPPED. Trong Swagger, gửi nguồn RTSP hoặc đường dẫn ngoài `data/videos`: phải nhận 422.
7. Dừng các phiên, thoát server bằng Ctrl+C. Ghi kết quả webcam và ảnh trình diễn vào hồ sơ của nhóm; bộ test tự động không tự xác nhận quyền camera hoặc nguồn UAV thật.

Với Swagger local, đăng nhập Web trước; lấy `csrf_token` từ `GET /auth/me`, nhập ở **Authorize** để gửi header cho các lệnh thay đổi dữ liệu. Production tắt Swagger mặc định.

Sau khi triển khai public, chạy `verify_deployment.py --url https://uavcnpm.ductruc.site --username admin`. Script dùng HTTPS kiểm tra chứng chỉ thật, yêu cầu tài khoản Web và kiểm tra cookie/CSRF/logout; không sửa dữ liệu giám sát. Kết quả thực tế lưu riêng ở `runtime/verification/deployment.json`.
