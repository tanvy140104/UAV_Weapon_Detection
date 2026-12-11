# Thiết kế backend

## Phạm vi và tác nhân

Người vận hành tạo/chọn phiên, mở giám sát, xem lịch sử và ảnh, rồi xác nhận hoặc đánh dấu cảnh báo sai. Nguồn camera được mô phỏng bằng webcam/video trên laptop. FastAPI điều phối nghiệp vụ; PostgreSQL lưu dữ liệu lâu dài; YOLO11n là dịch vụ nhận diện tích hợp.

## Phân lớp

```mermaid
flowchart LR
    Web[Web / Swagger] --> API[FastAPI routers]
    API --> Session[SessionService]
    API --> Video[VideoService]
    API --> History[DetectionHistoryService]
    API --> Alert[AlertService]
    Video --> AI[DetectionService / YOLO]
    Video --> History
    History --> Evidence[EvidenceService / JPEG]
    Session --> DB[(PostgreSQL)]
    History --> DB
    Alert --> DB
    API --> Evidence
```

Router kiểm tra request và ánh xạ mã HTTP. Service quản lý quy tắc nghiệp vụ và transaction. Kết nối DB lấy cấu hình từ môi trường hoặc `.env`; SQL sử dụng tham số cho dữ liệu người dùng.

## Vòng đời phiên

```mermaid
stateDiagram-v2
    [*] --> STOPPED: tạo phiên
    STOPPED --> RUNNING: nguồn video hợp lệ / start
    RUNNING --> STOPPED: stop hoặc ngắt stream
    RUNNING --> ERROR: lỗi video, AI, lưu DB hoặc bằng chứng
    ERROR --> STOPPED: stop / đặt lại
```

Một lần chuyển trạng thái giữ khóa `SELECT ... FOR UPDATE` trên phiên. Hai yêu cầu bắt đầu đồng thời chỉ có một yêu cầu thành công; yêu cầu còn lại nhận 409.

`start` kiểm tra khả năng đọc nguồn và chuyển trạng thái. Trình duyệt mở API monitor để backend bắt đầu đọc/nhận diện. Đây là giám sát gắn với kết nối Web, chưa phải tác vụ nền chạy độc lập khi trình duyệt đóng.

VideoService giữ token sở hữu stream trong một tiến trình. Token cũ không được giải phóng stream mới. Camera đang được sử dụng không được mở bởi một monitor khác. Phiên chưa giải phóng stream không được khởi động lại ngay, tránh luồng cũ tác động phiên mới.

## Dữ liệu

```mermaid
erDiagram
    sessions ||--o{ detections : contains
    sessions {
        text session_id PK
        text source_type
        text source
        text status
        timestamp created_at
        text last_error
    }
    detections {
        bigint detection_id PK
        text session_id FK
        text label
        float confidence
        float x1
        float y1
        float x2
        float y2
        timestamp detected_at
        text alert_status
        text snapshot_path
    }
```

Schema mới có khóa ngoại, CHECK cho trạng thái/nhãn/confidence/bbox, và index phục vụ kiểm tra cooldown, lọc cảnh báo và liệt kê phiên. Thời gian được lưu theo UTC; Web hiển thị giờ Việt Nam. Script khởi tạo bổ sung cột/index vào DB cũ và không xóa dữ liệu; không tự sửa dữ liệu hoặc thay toàn bộ constraint cũ.

## Ghi phát hiện và bằng chứng

1. Kiểm tra nhãn, confidence hữu hạn trong [0,1], bounding box hợp lệ.
2. Mở transaction, khóa bản ghi phiên.
3. Nếu phiên đã dừng: bỏ qua batch; không ghi sự kiện.
4. Với mỗi nhãn: kiểm tra sự kiện trong 5 giây gần nhất; bỏ qua sự kiện trùng.
5. Tạo detection, ghi JPEG qua tệp tạm rồi thay thế tệp hoàn chỉnh.
6. Ghi đường dẫn ảnh trong cùng transaction; commit khi cả batch thành công.
7. Nếu có exception: rollback DB và dọn các JPEG đã tạo trong batch.

Khóa phiên dùng chung với thao tác stop và với các luồng ghi khác, nên stop thành công trước thì không có ghi muộn; hai writer không cùng vượt qua kiểm tra cooldown. Cooldown gom sự kiện theo nhãn/phiên, không phải theo từng vật thể.

DB và filesystem không có transaction phân tán: nếu tiến trình bị tắt ngay giữa lúc ghi ảnh và commit, có thể còn ảnh không liên kết. Cơ chế hoàn tác hiện tại xử lý các exception thông thường; chưa có tác vụ dọn ảnh mồ côi sau sự cố tiến trình.

## Tra cứu và duyệt cảnh báo

API lịch sử hỗ trợ phiên, nhãn, trạng thái, thời gian và limit/offset. Tên cột/điều kiện do backend định nghĩa, giá trị lọc truyền bằng tham số SQL. Count và dữ liệu trang đọc trong cùng snapshot PostgreSQL.

Cập nhật cảnh báo dùng `UPDATE ... RETURNING`. Chỉ chấp nhận ba trạng thái NEW/CONFIRMED/FALSE_POSITIVE; ID không tồn tại trả 404. API ảnh kiểm tra đường dẫn nằm trong thư mục evidence trước khi trả JPEG.

## Lỗi và khả năng vận hành

| HTTP | Trường hợp |
| --- | --- |
| 400 | Đường dẫn bằng chứng/nguồn cũ không hợp lệ |
| 404 | Không có phiên, detection, video hoặc ảnh |
| 409 | Chuyển trạng thái sai hoặc stream/camera đang được sử dụng |
| 413 | Ảnh gửi lên vượt 10 MB |
| 415 | Content-Type ảnh không được hỗ trợ |
| 422 | Request/bộ lọc sai hoặc nguồn video không đọc được |
| 503 | DB/schema chưa sẵn sàng hoặc dịch vụ nhận diện ảnh gặp lỗi |
| 500 | Lỗi chưa dự kiến; trả thông báo chung và request ID |

Lỗi sau khi stream đã gửi HTTP 200 không thể đổi mã HTTP. Backend ghi log, chuyển phiên thành ERROR và kết thúc stream; Web kiểm tra trạng thái phiên mỗi 2 giây để hiển thị lỗi và cho phép đặt lại.

`/health` là kiểm tra tiến trình; `/health/ready` truy vấn các cột cần thiết của DB và kiểm tra tệp model. Readiness không chạy suy luận thử.

Phạm vi triển khai hiện tại là ứng dụng local, một worker. Xác thực nhiều người dùng, phân quyền, UAV/RTSP thật và worker phân tán là phần mở rộng, chưa thuộc bản demo này.

## Sơ đồ triển khai trên laptop (High-Level 02)

Sơ đồ phân lớp ở đầu tài liệu là High-Level 01. Sơ đồ dưới mô tả vị trí triển khai; webcam/video mô phỏng nguồn UAV. Cả `backend.main:app` và `backend.main_pg:app` đều trỏ tới ứng dụng PostgreSQL.

```mermaid
flowchart TB
    Operator[Người vận hành] --> Browser[Trình duyệt Web / Swagger]
    subgraph Laptop[Laptop - một tiến trình ứng dụng]
        Browser -->|HTTP / MJPEG| App[FastAPI + services]
        Source[Webcam hoặc video trong data/videos] -->|OpenCV| App
        App --> Weights[YOLO11n - best.pt hiện tại]
        App --> Files[Ảnh JPEG trong data/evidence]
        App -->|SQL / transaction| Postgres[(PostgreSQL local)]
    end
```

## Ca sử dụng

### Use Case 01 — Quản lý phiên và giám sát

```mermaid
flowchart LR
    Operator[Người vận hành] --> Create([Tạo và chọn phiên])
    Operator --> Start([Bắt đầu giám sát])
    Operator --> Stop([Dừng hoặc đặt lại phiên lỗi])
    Operator --> Watch([Xem video có khung bao])
    Source[Nguồn webcam/video] --> Watch
    Start -. kiểm tra nguồn .-> Source
    Watch -. gọi nhận diện .-> AI([Phát hiện dao, gậy, súng])
    AI -. khi có phát hiện .-> Save([Lưu lịch sử và ảnh])
```

### Use Case 02 — Tra cứu và duyệt cảnh báo

```mermaid
flowchart LR
    Operator[Người vận hành] --> Search([Lọc và phân trang lịch sử])
    Operator --> Image([Xem ảnh bằng chứng])
    Operator --> Review([Duyệt cảnh báo])
    Review -. lựa chọn .-> Confirm([Xác nhận])
    Review -. lựa chọn .-> False([Nhận diện sai])
    Review -. lựa chọn .-> Reset([Đặt lại NEW])
    Search -. chọn phát hiện .-> Image
```

| Thuộc tính | UC01 — Giám sát phiên |
| --- | --- |
| Tác nhân | Người vận hành; webcam/video cung cấp khung hình |
| Tiền điều kiện | Backend, PostgreSQL và model sẵn sàng; nguồn nằm trong phạm vi hỗ trợ |
| Luồng chính | Tạo/chọn phiên STOPPED → start kiểm tra nguồn → RUNNING → Web mở monitor → nhận diện, lưu sự kiện/ảnh → stop |
| Luồng thay thế | Nguồn không đọc được: từ chối start; monitor trùng: 409; lỗi trong giám sát: ERROR; đặt lại bằng stop |
| Hậu điều kiện | Phiên STOPPED sau dừng/ngắt; dữ liệu đã commit vẫn được giữ; ERROR chỉ được khởi động lại sau khi đặt lại |

| Thuộc tính | UC02 — Duyệt cảnh báo |
| --- | --- |
| Tác nhân | Người vận hành |
| Tiền điều kiện | Có dữ liệu phát hiện; PostgreSQL truy cập được |
| Luồng chính | Lọc lịch sử → chọn ảnh → kiểm tra → cập nhật CONFIRMED hoặc FALSE_POSITIVE → tải lại dữ liệu |
| Luồng thay thế | Không có ảnh: không hiện nút; ảnh thiếu: 404; ID không tồn tại: 404; có thể đặt lại NEW |
| Hậu điều kiện | Trạng thái được lưu vào PostgreSQL; bộ lọc và lần tải trang tiếp theo phản ánh trạng thái đã lưu |

## Sơ đồ lớp

### Class 01 — Mô hình miền dữ liệu

`DetectionRecord` biểu diễn một bản ghi dữ liệu, không phải lớp Python mới. Mô hình hiện lưu các bản ghi này bằng SQL và dictionary.

```mermaid
classDiagram
    class SessionResponse {
        +str session_id
        +str source_type
        +str source
        +SessionStatus status
        +datetime created_at
        +str last_error
    }
    class DetectionRecord {
        +int detection_id
        +str session_id
        +str label
        +float confidence
        +float x1
        +float y1
        +float x2
        +float y2
        +datetime detected_at
        +AlertStatus alert_status
        +str snapshot_path
    }
    class SessionStatus {
        <<enumeration>>
        STOPPED
        RUNNING
        ERROR
    }
    class AlertStatus {
        <<enumeration>>
        NEW
        CONFIRMED
        FALSE_POSITIVE
    }
    SessionResponse "1" --> "0..*" DetectionRecord : chứa
    SessionResponse --> SessionStatus
    DetectionRecord --> AlertStatus
```

### Class 02 — Các dịch vụ đang triển khai

Tên lớp tương ứng các service trong `backend/services/*_pg.py` và `evidence_service.py`. Thành phần nhận diện là mô-đun hàm, không bổ sung lớp AI giả định.

```mermaid
classDiagram
    class SessionService {
        +create_session(request)
        +get_session_config(session_id)
        +update_session_status(session_id, new_status)
        +mark_stream_error(session_id)
    }
    class VideoService {
        +reserve_monitor(session_id)
        +release_monitor(session_id, token, finish)
        +get_video_info(session_id)
        +generate_monitoring_stream(session_id, token)
    }
    class DetectionHistoryService {
        +int cooldown_seconds
        +save_detections(session_id, detections, frame)
        +get_history_page(session_id, limit, offset)
    }
    class EvidenceService {
        +save_snapshot(frame, session_id, detection_id)
        +get_snapshot_path(relative_path)
    }
    class AlertService {
        +update_alert_status(detection_id, alert_status)
    }
    VideoService --> SessionService
    VideoService --> DetectionHistoryService
    DetectionHistoryService --> EvidenceService
```

## Sơ đồ tuần tự

### Sequence 01 — Giám sát và ghi phát hiện

```mermaid
sequenceDiagram
    actor User as Người vận hành
    participant Web
    participant API as FastAPI
    participant Video as VideoService
    participant AI as detect_frame
    participant History as DetectionHistoryService
    participant Evidence as EvidenceService
    participant DB as PostgreSQL
    User->>Web: Bắt đầu phiên
    Web->>API: POST /sessions/{id}/start
    API->>Video: Kiểm tra nguồn và quyền mở
    API->>DB: Khóa phiên, chuyển RUNNING
    DB-->>API: Trạng thái đã cập nhật
    API-->>Web: RUNNING
    Web->>API: GET /videos/sessions/{id}/monitor
    API->>Video: Giữ token và mở luồng
    loop Mỗi khung hình khi phiên RUNNING
        Video->>AI: Nhận diện
        AI-->>Video: Các phát hiện
        opt Có phát hiện và đến kỳ lưu
            Video->>History: Lưu phát hiện và frame
            History->>DB: Khóa phiên, kiểm tra cooldown
            opt Chưa trùng cùng nhãn trong 5 giây
                History->>DB: INSERT detection
                History->>Evidence: Ghi JPEG hoàn chỉnh
                Evidence-->>History: Đường dẫn tương đối
                History->>DB: UPDATE snapshot_path, COMMIT
            end
        end
        Video-->>Web: Frame JPEG có bbox
    end
    User->>Web: Dừng
    Web->>API: POST /sessions/{id}/stop
    API->>DB: Khóa phiên, chuyển STOPPED
    Video->>Video: Đóng capture, giải phóng token
```

### Sequence 02 — Xem ảnh và duyệt cảnh báo

```mermaid
sequenceDiagram
    actor User as Người vận hành
    participant Web
    participant API as FastAPI
    participant History as DetectionHistoryService
    participant Evidence as EvidenceService
    participant Alert as AlertService
    participant DB as PostgreSQL
    User->>Web: Lọc lịch sử
    Web->>API: GET /api/history với bộ lọc
    API->>History: get_history_page
    History->>DB: COUNT và SELECT trong cùng snapshot
    DB-->>History: Danh sách và tổng số
    History-->>API: Trang lịch sử
    API-->>Web: JSON kết quả
    User->>Web: Xem ảnh
    Web->>API: GET /api/evidence/{id}/image
    API->>DB: Đọc snapshot_path
    API->>Evidence: Kiểm tra đường dẫn trong evidence
    Evidence-->>API: Đường dẫn JPEG hợp lệ
    API-->>Web: JPEG
    User->>Web: Xác nhận hoặc Nhận diện sai
    Web->>API: PATCH /api/alerts/{id}/status
    API->>Alert: update_alert_status
    Alert->>DB: UPDATE RETURNING
    DB-->>Alert: Bản ghi đã cập nhật
    Alert-->>API: Trạng thái đã lưu
    API-->>Web: JSON kết quả
    Web->>API: Tải lại lịch sử theo bộ lọc
```

## Sơ đồ hoạt động

### Activity 01 — Vận hành phiên

```mermaid
flowchart TD
    A([Bắt đầu]) --> B[Tạo hoặc chọn phiên]
    B --> C{Phiên STOPPED?}
    C -->|Không| D[Dừng hoặc đặt lại phiên lỗi]
    D --> B
    C -->|Có| E[Kiểm tra nguồn và quyền mở]
    E --> F{Nguồn hợp lệ?}
    F -->|Không| G[Thông báo lỗi, giữ STOPPED]
    G --> B
    F -->|Có| H[Chuyển RUNNING và mở monitor]
    H --> I[Đọc frame và nhận diện]
    I --> J{Đọc hoặc xử lý lỗi?}
    J -->|Có| K[Chuyển ERROR, đóng luồng]
    K --> D
    J -->|Không| L[Lưu phát hiện nếu hợp lệ và không trùng]
    L --> M[Trả frame có bbox]
    M --> N{Dừng hoặc ngắt kết nối?}
    N -->|Không| I
    N -->|Có| O[Đóng capture, giải phóng token, STOPPED]
    O --> P([Kết thúc])
```

### Activity 02 — Duyệt lịch sử

```mermaid
flowchart TD
    A([Bắt đầu]) --> B[Nhập bộ lọc]
    B --> C[Truy vấn lịch sử]
    C --> D{Có phát hiện?}
    D -->|Không| E[Thông báo không có kết quả]
    E --> B
    D -->|Có| F[Chọn phát hiện và xem ảnh nếu có]
    F --> G{Kết luận của người vận hành}
    G -->|Đúng| H[Chọn CONFIRMED]
    G -->|Sai| I[Chọn FALSE_POSITIVE]
    G -->|Cần duyệt lại| J[Chọn NEW]
    H --> K[Cập nhật trạng thái trong PostgreSQL]
    I --> K
    J --> K
    K --> L[Tải lại lịch sử và bộ lọc]
    L --> M([Kết thúc])
```

## State 02 — Vòng đời cảnh báo

State 01 là vòng đời phiên đã trình bày ở đầu tài liệu. API cho phép cập nhật giữa ba trạng thái; Web cung cấp Xác nhận/Nhận diện sai khi NEW, và Đặt lại khi đã duyệt.

```mermaid
stateDiagram-v2
    [*] --> NEW: lưu phát hiện
    NEW --> CONFIRMED: xác nhận
    NEW --> FALSE_POSITIVE: nhận diện sai
    CONFIRMED --> NEW: đặt lại
    FALSE_POSITIVE --> NEW: đặt lại
    CONFIRMED --> FALSE_POSITIVE: cập nhật qua API
    FALSE_POSITIVE --> CONFIRMED: cập nhật qua API
```

Các sơ đồ mô tả phần mềm hiện tại, không chứng minh độ chính xác AI hoặc kết nối UAV thật. Mô hình AI hiện có được giữ nguyên trong phạm vi môn học.
