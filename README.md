# UAV Weapon Detection — Bản bàn giao đồ án Công nghệ phần mềm

Hệ thống quản lý phiên giám sát bằng video/webcam, tích hợp YOLO11n, lưu phát hiện và ảnh bằng chứng vào PostgreSQL, cho phép tra cứu và duyệt cảnh báo trên Web. Phạm vi hiện tại: chạy trên laptop, webcam mô phỏng nguồn UAV.

Trọng tâm của đồ án là nghiệp vụ backend, tính toàn vẹn dữ liệu, xử lý lỗi và kiểm thử. Kết quả AI hỗ trợ người dùng xem xét cảnh báo.

**Đã hoàn thành và chốt bàn giao ngày 16/12/2026.** [Báo cáo cuối – Word](docs/Bao_cao_cuoi_cung_UAV_Weapon_Detection_16-12-2026.docx) · [PDF](docs/Bao_cao_cuoi_cung_UAV_Weapon_Detection_16-12-2026.pdf) · [Hồ sơ bàn giao](HANDOVER.md). Báo cáo có đủ 12 sơ đồ cũ và ba ảnh kiểm tra thật đã được chọn. Các bản báo cáo trước được thay thế bằng bản cuối này.

**Bản 2.0 yêu cầu đăng nhập** cho Web, API, lịch sử, ảnh bằng chứng và luồng video. Không có tài khoản/mật khẩu mặc định. Mật khẩu tài khoản Web khác với mật khẩu PostgreSQL.

Kiểm thử chốt ngày 16/12/2026: **56/56 bài đạt**, có trình duyệt qua Caddy thật và kiểm tra suy luận model thật. Xem [kết quả](docs/evidence/final_tests/summary.json), [nghiệm thu thực tế và HTTPS](docs/evidence/acceptance/README.md), [phạm vi kiểm thử](docs/BACKEND_TESTING.md#nghiệm-thu-cuối-ngày-16122026).

Triển khai public trên Windows tại **https://uavcnpm.ductruc.site**: xem [hướng dẫn Caddy + Cloudflare Tunnel](#triển-khai-windows-caddy--cloudflare-tunnel).

## Kiểm tra nhanh trước buổi báo cáo

```powershell
.\.venv\Scripts\python.exe check_project.py --ai
```

Lệnh kiểm tra thư viện, giao diện, video mẫu và chạy một khung hình qua **model thật**. Kết quả phải có toàn bộ dòng `[PASS]`, được lưu trong `runtime/verification/latest.json`. Lệnh này không mở camera, không huấn luyện và không sửa dữ liệu. Thêm `--database` để kiểm tra cả cấu hình PostgreSQL và schema hiện tại; nếu chưa đặt mật khẩu, chương trình hỏi nhập ẩn.

## Chạy trên môi trường hiện có

Dùng Python 3.12 trong `.venv`. PostgreSQL phải đang chạy.

1. Cấu hình biến môi trường theo [.env.example](.env.example) cho local HTTP. Có thể sao chép thành `.env`, điền mật khẩu cục bộ; không đưa tệp này vào kho mã nguồn. Với production, dùng mẫu riêng ở phần triển khai phía dưới. Chế độ local có thể hỏi nhập mật khẩu PostgreSQL; production yêu cầu cấu hình sẵn trong môi trường riêng.
2. Khởi tạo hoặc cập nhật schema một lần, **kể cả database cũ**, để bổ sung các bảng tài khoản/phiên đăng nhập và cấu trúc cần thiết:

   ```powershell
   .\.venv\Scripts\python.exe -m backend.database.init_pg
   ```

   Lệnh này không xóa lịch sử hay bảng có sẵn. Tài khoản kết nối cần quyền tạo/đổi cấu trúc bảng; xem SQL trước tại [schema.sql](backend/database/schema.sql).

3. Tạo tài khoản quản trị Web một lần. Lệnh hỏi mật khẩu mới và xác nhận, tối thiểu 12 ký tự:

   ```powershell
   .\.venv\Scripts\python.exe manage_users.py create-admin --username admin
   ```

4. Chạy:

   ```powershell
   .\.venv\Scripts\python.exe run_backend_pg.py
   ```

Mở [đăng nhập](http://127.0.0.1:8003/login), sau đó vào Web. Launcher kiểm tra database/schema, quản trị viên và tệp model trước khi chạy. Swagger local yêu cầu đăng nhập trên cùng hostname; để gọi POST/PATCH, lấy `csrf_token` từ `GET /auth/me` rồi nhập vào nút **Authorize**. Swagger mặc định tắt ở production.

## Cài trên máy mới

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Tệp requirements ghi phiên bản đang dùng trên máy phát triển. CPU được hỗ trợ; CUDA phụ thuộc bản PyTorch và driver trên máy. Cần mang theo model `models/trained/gks_field_ft_10e/weights/best.pt` và ít nhất một video trong `data/videos`.

Sau khi cài PostgreSQL, mở psql với tài khoản quản trị và tạo database/user nếu chưa có:

```sql
CREATE ROLE uav_backend LOGIN;
\password uav_backend
CREATE DATABASE uav_weapon_detection OWNER uav_backend;
```

Lệnh `\password` là lệnh của psql để nhập mật khẩu ẩn. Với database hiện có, dùng lại tài khoản và thông tin kết nối phù hợp; không chạy lại lệnh tạo role/database. Tiếp tục theo phần chạy môi trường hiện có.

Các biến cấu hình: `UAV_PG_HOST`, `UAV_PG_PORT`, `UAV_PG_DATABASE`, `UAV_PG_USER`, `UAV_PG_PASSWORD`, `UAV_HOST`, `UAV_PORT`. Biến đã đặt trong shell được ưu tiên hơn `.env`.

## Chức năng và quy tắc backend

- Tạo, liệt kê có phân trang, xem và bắt đầu/dừng phiên giám sát.
- Chỉ nhận nguồn `file` trong `data/videos` hoặc camera index 0–99; RTSP chưa được hỗ trợ.
- Kiểm tra nguồn đọc được trước khi chuyển phiên sang `RUNNING`.
- Mỗi phiên chỉ có một luồng giám sát; một camera chỉ thuộc một luồng giám sát tại một thời điểm.
- Tối đa hai luồng giám sát cùng lúc. Luồng đang mở kiểm tra hiệu lực đăng nhập mỗi giây và kết thúc khi phiên đăng nhập bị thu hồi hoặc hết hạn.
- Khi stream hoạt động: nhận diện → vẽ khung → lưu sự kiện và ảnh JPEG → trả SSE trên Web. MJPEG vẫn có ở API cho client phù hợp.
- Chống lưu trùng cùng nhãn/cùng phiên trong 5 giây; dùng khóa bản ghi PostgreSQL để xử lý các luồng ghi đồng thời.
- Chỉ lưu phát hiện khi phiên còn `RUNNING`, kiểm tra trạng thái trong cùng transaction với thao tác ghi.
- Khi lưu ảnh hoặc cập nhật DB thất bại: rollback batch và dọn ảnh đã tạo trong batch.
- Lỗi giám sát chuyển phiên sang `ERROR`. Dừng/đặt lại để về `STOPPED`, sau đó bắt đầu lại.
- Ngắt kết nối stream kết thúc phiên đang chạy. Nút bắt đầu chỉ chuyển trạng thái; xử lý video diễn ra khi Web mở stream giám sát.
- Tra cứu lịch sử theo phiên, nhãn, trạng thái cảnh báo, khoảng thời gian; phân trang `limit/offset`.
- Xem ảnh bằng chứng; chuyển cảnh báo giữa `NEW`, `CONFIRMED`, `FALSE_POSITIVE`.
- API trả 503 khi database không sẵn sàng; log và header `X-Request-ID` giúp tìm yêu cầu gặp lỗi.

Chạy **một worker** theo launcher vì quyền sở hữu camera/stream được quản lý trong bộ nhớ của tiến trình. Sau khi tiến trình bị tắt đột ngột, phiên có thể còn `RUNNING` trong DB; dừng phiên qua Web/API rồi bắt đầu lại.

## API chính

| API | Mục đích |
| --- | --- |
| `GET /health` | Tiến trình backend đang phản hồi |
| `GET /health/ready` | Cần đăng nhập; DB/schema truy vấn được và tệp model tồn tại; chưa đo chất lượng AI |
| `POST /auth/login` | Đăng nhập bằng JSON và Origin hợp lệ; trả cookie HttpOnly |
| `GET /auth/me` | Thông tin tài khoản và CSRF token của phiên hiện tại |
| `POST /auth/logout` | Thu hồi phiên đăng nhập; yêu cầu CSRF |
| `POST /auth/password` | Đổi mật khẩu và thu hồi tất cả phiên của tài khoản; yêu cầu CSRF |
| `POST /sessions` | Tạo phiên, trạng thái ban đầu STOPPED |
| `GET /sessions?limit=50&offset=0` | Danh sách phiên |
| `GET /sessions/{id}` | Nguồn, trạng thái, thời điểm tạo, lỗi gần nhất |
| `POST /sessions/{id}/start` | Kiểm tra nguồn và bắt đầu |
| `POST /sessions/{id}/stop` | Dừng hoặc đặt lại phiên ERROR |
| `GET /videos/sessions/{id}/monitor?transport=sse` | Stream SSE có AI và lưu sự kiện; cần quyền vận hành |
| `GET /api/history` | Lịch sử có bộ lọc và phân trang |
| `PATCH /api/alerts/{id}/status` | Duyệt cảnh báo |
| `GET /api/evidence/{id}/image` | JPEG bằng chứng |
| `POST /api/detection/image` | Nhận diện ảnh JPG/PNG binary, tối đa 10 MB |

Ví dụ tạo phiên:

```json
{"source_type": "file", "source": "data/videos/test.mp4"}
```

Ví dụ lọc: `/api/history?label=knife&alert_status=NEW&limit=20&offset=0`. Có thể thêm `session_id`, `date_from`, `date_to` dạng ISO 8601. Thời gian không có múi giờ được hiểu là UTC. Response giữ các trường cũ và bổ sung `total`, `limit`, `offset`.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -u run_backend_tests.py
.\.venv\Scripts\python.exe -u run_backend_tests.py --browser
.\.venv\Scripts\python.exe -u run_backend_tests.py --browser --real-ai
```

Runner tìm PostgreSQL trong PATH hoặc thư mục cài thông dụng; có thể truyền `--pg-bin "D:\PostgreSQL\18\bin"`. Nó tạo cluster/database tạm trên cổng localhost riêng, chạy test rồi dừng và xóa cluster đã tạo. Không kết nối đến database đang dùng để demo. Log được giữ trong `runtime/test-runs/<run>/`.

`--browser` dùng Microsoft Edge ở chế độ ẩn. Test Web dùng AI cố định trong **server dành riêng cho kiểm thử**, kiểm tra luồng tạo phiên → giám sát video → lưu DB/ảnh → xem ảnh → duyệt/lọc cảnh báo. Bản chạy `run_backend_pg.py` vẫn dùng model thật.

`--real-ai` bổ sung bước nạp model thật, kiểm tra thứ tự lớp và suy luận một khung video. Bước này chứng minh thành phần AI chạy được, không đo độ chính xác nhận diện. Khi chạy cả hai cờ, mở `summary.json` trong thư mục log: `success` phải là `true`, `failures/errors` bằng 0 và `real_ai_passed` là `true`. Ảnh kiểm thử Web được lưu riêng trong thư mục của lần chạy; không ghi vào `data/evidence` của ứng dụng.

Để kiểm thử đầy đủ qua Caddy đã tải:

```powershell
.\.venv\Scripts\python.exe -u run_backend_tests.py --browser --real-ai --caddy-bin runtime/tools/caddy.exe
```

Runner dùng tài khoản fixture chỉ trong database tạm, không tạo tài khoản mặc định trong database triển khai. Các bài kiểm thử xác thực vẫn đi qua đăng nhập, cookie, CSRF và phân quyền thật.

## Tài khoản và quyền

| Vai trò | Quyền |
| --- | --- |
| `admin` | Vận hành đầy đủ; hệ thống yêu cầu có ít nhất một quản trị viên hoạt động |
| `operator` | Tạo/bắt đầu/dừng phiên, nhận diện ảnh, xem và duyệt cảnh báo |
| `viewer` | Đọc danh sách phiên, lịch sử và ảnh bằng chứng; không mở nguồn video, nhận diện ảnh hoặc sửa dữ liệu |

Các tài khoản được cấp dùng chung không gian giám sát của nhóm; đây không phải hệ thống tách dữ liệu giữa nhiều tổ chức. Quản lý tài khoản được thực hiện bằng CLI trên máy chủ, không có đăng ký tài khoản public:

```powershell
.\.venv\Scripts\python.exe manage_users.py create --username operator1 --role operator
.\.venv\Scripts\python.exe manage_users.py create --username reviewer --role viewer
.\.venv\Scripts\python.exe manage_users.py list
.\.venv\Scripts\python.exe manage_users.py set-password --username operator1
.\.venv\Scripts\python.exe manage_users.py disable --username operator1
.\.venv\Scripts\python.exe manage_users.py enable --username operator1
```

Mật khẩu được băm scrypt, không lưu dạng rõ. Cookie phiên production dùng `__Host-`, Secure, HttpOnly, SameSite=Strict. Phiên hết hạn tuyệt đối sau 8 giờ hoặc sau 30 phút không hoạt động theo cấu hình; đổi mật khẩu/khóa tài khoản thu hồi các phiên. Đăng nhập giới hạn 5 lần sai mỗi tài khoản và 60 yêu cầu mỗi địa chỉ trong cửa sổ 15 phút; số đếm lưu PostgreSQL nên không mất khi restart. Nhập đúng mật khẩu xóa số lần sai của tài khoản. Có thể đặt lại mật khẩu bằng CLI nếu bị khóa do thử sai. Mỗi tài khoản có tối đa 5 phiên đăng nhập còn hiệu lực.

## Triển khai Windows: Caddy + Cloudflare Tunnel

Luồng kết nối: trình duyệt HTTPS → Cloudflare → tunnel mã hóa → Caddy `127.0.0.1:8080` → FastAPI `127.0.0.1:8003` → PostgreSQL local. Không cần mở cổng router. HTTPS kết thúc ở Cloudflare; hai chặng HTTP tại origin đều chỉ chạy trên cùng máy Windows.

### 1. Cài thư viện và chuẩn bị công cụ

Tại PowerShell ở thư mục gốc dự án:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/download-tools.ps1
```

Script tải bản phát hành Windows amd64 chính thức vào `runtime/tools`, kiểm tra checksum Caddy và kiểm tra kích thước/checksum cloudflared nếu bản phát hành cung cấp digest. Không cài dịch vụ hoặc mở tunnel ở bước này. Trên máy phát triển hiện tại đã có các công cụ này; có thể bỏ bước tải nếu tệp còn tồn tại.

### 2. Cấu hình riêng và tạo quản trị viên

Nếu chưa có `.env`, sao chép mẫu production. Nếu đã có, cập nhật thủ công các biến từ mẫu để giữ thông tin kết nối hiện có:

```powershell
if (-not (Test-Path .env)) { Copy-Item deploy/.env.production.example .env }
notepad .env
```

Điền `UAV_PG_PASSWORD` và kiểm tra database/user. Giữ `UAV_ENV=production`, `UAV_PUBLIC_ORIGIN=https://uavcnpm.ductruc.site`, hostname tương ứng, cookie Secure và bind `127.0.0.1`. Nếu mật khẩu chứa `#`, khoảng trắng hoặc ký tự đặc biệt, dùng dấu nháy phù hợp trong `.env`. Biến môi trường đã đặt ở PowerShell được ưu tiên hơn `.env`; bỏ các giá trị cũ nếu chúng khác cấu hình muốn dùng.

```powershell
.\.venv\Scripts\python.exe -m backend.database.init_pg
.\.venv\Scripts\python.exe manage_users.py create-admin --username admin
.\.venv\Scripts\python.exe check_project.py --ai --database
```

Mật khẩu được hỏi ở lệnh tạo quản trị viên là mật khẩu **Web mới**, không phải mật khẩu tài khoản PostgreSQL. Nếu quản trị viên đã tồn tại, bỏ bước tạo hoặc dùng `set-password` để đặt lại. Không đưa `.env` vào GitHub.

### 3. Tạo Cloudflare Tunnel và route tên miền

Trong tài khoản Cloudflare quản lý `ductruc.site`, tạo một tunnel loại **cloudflared**, rồi thêm Published application route:

| Trường | Giá trị |
| --- | --- |
| Public hostname | `uavcnpm.ductruc.site` |
| Service type | `HTTP` |
| Service URL | `127.0.0.1:8080` |
| HTTP Host Header, nếu có cấu hình origin | `uavcnpm.ductruc.site` |

Bật chuyển hướng HTTP sang HTTPS tại Cloudflare. Đặt Cache Rule **Bypass cache** cho toàn bộ hostname; không bật Cache Everything/Rocket Loader cho ứng dụng. Giữ chunked encoding mặc định. Nếu đã có bản ghi DNS hoặc tunnel cho hostname này, rà soát route hiện có để tránh tạo trùng.

Lấy token kết nối tunnel trong dashboard và lưu riêng trên máy:

```powershell
New-Item -ItemType Directory -Path runtime/secrets -Force
notepad runtime/secrets/tunnel-token.txt
```

Chỉ dán **giá trị token**, không dán cả lệnh `cloudflared ... --token ...`. Tệp token không được đưa lên Git hoặc gói nộp bài. Không gửi token vào cuộc trò chuyện. Có thể giới hạn quyền đọc các tệp riêng cho tài khoản Windows vận hành, SYSTEM và Administrators bằng:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/protect-secrets.ps1
```

Nếu dùng tunnel tự quản lý bằng UUID/credentials JSON, thay thế bước token bằng mẫu `deploy/cloudflared.yml.example`, sao chép thành `deploy/cloudflared.yml` và điền thông tin. Script chạy tunnel tự chọn token-file nếu có, nếu không dùng YAML. Không cần dùng cả hai cách.

### 4. Chạy ba tiến trình

Mở ba cửa sổ PowerShell, cùng ở thư mục gốc, mỗi cửa sổ chạy một lệnh:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/start-backend.ps1
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/start-caddy.ps1
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/start-tunnel.ps1
```

Mở **https://uavcnpm.ductruc.site/login**, đăng nhập bằng tài khoản Web vừa tạo. Ở chế độ production không đăng nhập qua `http://127.0.0.1:8003` vì cookie bắt buộc HTTPS và Host bị giới hạn. Swagger tắt mặc định; nếu thực sự cần, bật `UAV_ENABLE_API_DOCS=true`, restart backend, đăng nhập trước rồi mới truy cập `/docs`.

Nguồn `0` là webcam của **máy Windows chạy backend**, không phải camera của điện thoại hoặc máy khách đang mở website. Máy phải đang bật, kết nối mạng và còn quyền truy cập webcam. Trọng số AI hiện tại không thay đổi.

### 5. Xác minh sau khi public

```powershell
.\.venv\Scripts\python.exe verify_deployment.py --url https://uavcnpm.ductruc.site --username admin
```

Lệnh kiểm tra HTTPS bằng chứng chỉ thật, chặn người chưa đăng nhập, cookie Secure/HttpOnly, HSTS, CSRF và thu hồi phiên sau đăng xuất. Mật khẩu Web được nhập ẩn; không sửa dữ liệu giám sát. Kết quả lưu ở `runtime/verification/deployment.json`. Sau đó thử video mẫu, webcam, lịch sử, ảnh, xác nhận và nhận diện sai trên giao diện. Ghi nhận kết quả nguồn thực tế riêng với kết quả kiểm thử tự động.

### Vận hành sau khi chạy thử thành công

Nếu muốn tự chạy khi đăng nhập Windows, có thể đăng ký ba Scheduled Tasks bằng lệnh dưới. Script không ghi đè task trùng tên, không lưu mật khẩu Windows và không được chạy tự động trong quá trình cài đặt:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/install-autostart.ps1
```

Các task `UAVWeapon-backend`, `UAVWeapon-caddy`, `UAVWeapon-tunnel` chạy bằng tài khoản Windows đang đăng nhập, phù hợp cho webcam. Chúng khởi chạy ở lần đăng nhập tiếp theo và thử restart tối đa 3 lần nếu lỗi. Log ghi vào `runtime/logs`. Tắt các cửa sổ chạy thủ công trước khi dùng task để tránh trùng cổng. Để dừng hoặc bỏ tự khởi chạy, dùng Task Scheduler với đúng ba tên trên. Không để laptop sleep khi phục vụ website.

Sao lưu PostgreSQL bằng công cụ `pg_dump` của bản PostgreSQL đang cài và sao lưu cùng `data/evidence`. Thực hiện khi đã dừng các phiên giám sát để có cặp database/ảnh nhất quán; giữ bản sao lưu ở nơi riêng không public. Trước khi nâng cấp: dừng backend, sao lưu, cập nhật thư viện/mã, chạy `backend.database.init_pg` rồi chạy lại các bước kiểm tra. Schema hiện tại chỉ bổ sung, không tự xóa lịch sử. Giữ một worker vì camera và token giám sát đang được quản lý trong một tiến trình.

Tài liệu kỹ thuật được đối chiếu: [Caddy reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy), [Cloudflare streaming](https://developers.cloudflare.com/cloudflare-one/troubleshooting/tunnel/), [Tunnel run parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/run-parameters/), [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). SSE được dùng cho Web để tránh phụ thuộc vào việc buffer MJPEG qua tunnel; không gắn Content-Type giả cho luồng MJPEG.

Hướng dẫn thao tác và kết quả mong đợi nằm trong [kiểm thử backend](docs/BACKEND_TESTING.md). Chạy riêng `python -m unittest` sẽ bỏ qua phần cần PostgreSQL tạm; dùng runner ở trên để kiểm tra đầy đủ.

## Đóng gói nộp bài

```powershell
.\.venv\Scripts\python.exe build_submission.py
```

Tệp `runtime/submission/UAV_Weapon_Detection.zip` gồm mã nguồn đang dùng, kiểm thử, hướng dẫn, báo cáo mới nhất, model, video mẫu và các script/kết quả AI nhỏ còn có trên máy. Không chứa mật khẩu `.env`, `.venv`, database, ảnh sử dụng thật hoặc dataset huấn luyện. Giải nén trên máy khác rồi cài thư viện, tạo database/schema và cấu hình theo phần cài đặt ở trên. `submission_manifest.json` trong ZIP ghi mã SHA256 của các tệp để đối chiếu.

Xem [thiết kế backend](docs/BACKEND_DESIGN.md), [ma trận kiểm thử](docs/BACKEND_TESTING.md) và [kịch bản demo](DEMO_BACKEND.md).

## Cấu trúc

Khi đưa lên GitHub, `.gitignore` giữ model dùng bởi backend, video `test.mp4` và các tệp cấu hình/kết quả AI nhỏ phục vụ báo cáo; đồng thời loại `.env`, môi trường `.venv`, database, ảnh bằng chứng sử dụng thật, dataset, checkpoint khác và các lô ảnh huấn luyện. Ảnh kiểm thử Web trong `docs/evidence` được chia sẻ cùng tài liệu. Mỗi thành viên tự cài thư viện, cấu hình `.env` và khởi tạo PostgreSQL theo hướng dẫn ở trên. Bộ dữ liệu huấn luyện không đi kèm bản clone.

- `backend/api`: HTTP, validation và mã lỗi.
- `backend/services`: nghiệp vụ phiên, video, lịch sử, cảnh báo và ảnh.
- `backend/database`: kết nối, SQL schema, công cụ khởi tạo.
- `backend/main.py`: điểm vào tương thích, dùng cùng ứng dụng PostgreSQL với `backend/main_pg.py`.
- `frontend`: giao diện thao tác các API.
- `tests`: kiểm thử backend hiện tại với PostgreSQL thật.
- `project_archive`: script huấn luyện, đánh giá, tái tạo video mẫu và công cụ chuyển dữ liệu cũ còn giữ để phục vụ minh chứng.
- `models`, `data`, `runtime`: model, dữ liệu và tệp sinh khi chạy.

Các mô-đun SQLite, trang thử AI trùng chức năng và test thủ công cũ đã được đưa khỏi cây mã đang chạy. Lượt dọn ngày 16/12/2026 xóa bản lưu trữ mã cũ, báo cáo tiến độ đã thay thế, tệp tạm tạo tài liệu, bản tải trùng và dữ liệu kiểm thử cũ. Chi tiết nằm trong [biên bản dọn mới](docs/cleanup_manifest_20261216.json); biên bản ngày 07/12 chỉ giữ thông tin lịch sử, các đường dẫn archive cũ không còn dùng để khôi phục. Báo cáo hoàn chỉnh, tài liệu học của Vỹ, dữ liệu AI, sao lưu và ảnh bằng chứng được giữ lại. Bản hướng dẫn demo Word/PDF tạo trong lượt dọn đã được xóa theo yêu cầu sau đó; hướng dẫn demo được thực hiện từng lệnh qua chat.
