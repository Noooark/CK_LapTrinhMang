# 📝 Ứng dụng Kiểm tra Trắc nghiệm Trực tuyến

> Đồ án môn Lập trình Mạng - Mô hình Client-Server TCP

## 📋 Mô tả

Ứng dụng desktop cho phép tổ chức và thực hiện kiểm tra trắc nghiệm trực tuyến thông qua giao thức TCP. Hỗ trợ 3 vai trò: **Admin**, **Giáo viên**, **Sinh viên**.

## 🛠️ Công nghệ sử dụng

- **Ngôn ngữ**: Python 3.10+
- **Giao thức**: TCP Socket (JSON protocol với length-prefix framing)
- **Giao diện**: CustomTkinter
- **CSDL**: MySQL 8.0
- **Thư viện**: PyMySQL, bcrypt, Pillow

## ⚙️ Cài đặt

### 1. Cài đặt MySQL
- Tải và cài đặt MySQL 8.0: https://dev.mysql.com/downloads/
- Hoặc dùng XAMPP: https://www.apachefriends.org/

### 2. Tạo database và áp dụng migration

Với cơ sở dữ liệu đã có bảng `proctoring_events` và chức năng camera, chạy lệnh sau từ thư mục gốc để bổ sung cảnh báo quay đầu. Máy chủ kiểm tra hỗ trợ khi mở từng lượt thi.

```powershell
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_camera_head_turn.sql"
```

Với cơ sở dữ liệu mới, tạo bảng từ bản cấu trúc đã có các sự kiện camera bên dưới rồi áp dụng các migration lớp học, giao đề, công bố, nhật ký và hỗ trợ ở các mục tiếp theo. Bản này không chứa tài khoản mẫu.

```powershell
mysql -u root -p --execute="CREATE DATABASE quiz_app CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
mysql -u root -p --database=quiz_app --execute="SOURCE database/quiz_app.sql"
```

### 3. Cài đặt thư viện Python
```bash
python -m pip install -r requirements.txt
```

### 4. Cấu hình
Chỉnh sửa file `config.ini`:
```ini
[database]
host = localhost
port = 3306
user = root
password = your_password
db_name = quiz_app

[server]
host = 0.0.0.0
port = 9999

[client]
server_host = 127.0.0.1
server_port = 9999
```

## 🚀 Chạy ứng dụng

### Chạy Server
```bash
python -m server.main
```

### Chạy Client
```bash
python -m client.main
```

## Quản lý lớp học

Trên máy chạy MySQL, áp dụng hai migration sau vào cơ sở dữ liệu QuizApp, rồi khởi động
lại server và client với mã mới. Nếu đã có bảng lớp học, lệnh đầu có thể chạy lại an toàn.

```powershell
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_class_management.sql"
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_classroom_access.sql"
```

Với XAMPP, chọn cơ sở dữ liệu `quiz_app` trong phpMyAdmin rồi nhập hai tệp SQL theo thứ tự trên.

- **Giáo viên → Lớp học** tạo lớp, sao chép mã tham gia, xem danh sách và thêm hoặc gỡ học sinh.
  Khi thêm thủ công, nhập đúng tên đăng nhập của học sinh.
- **Sinh viên → Lớp của tôi** nhập mã 8 ký tự do giáo viên gửi và xem các lớp đã tham gia.
- **Admin → Lớp học** tra cứu lớp theo tên hoặc giáo viên. Với lớp cũ chưa có người phụ trách,
  chọn lớp và bấm **Phân công giáo viên**. Danh sách học sinh hiện có được giữ lại.

### Giao đề theo lớp

Sau các migration lớp học ở trên, áp dụng migration sau trên máy chủ MySQL rồi khởi động
lại server và client với mã mới.

```powershell
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_classroom_exams.sql"
```

- **Giáo viên → Giao đề và tiến độ** chọn đề nháp, một hoặc nhiều lớp phụ trách, giờ mở và hạn nộp
  theo giờ Việt Nam (UTC+7). Đề tự mở theo lịch và chuyển sang **Đã kết thúc** khi tới hạn nộp.
  Màn hình **Quản lý đề thi** tự cập nhật trạng thái.
- Chọn một dòng đề và lớp để xem trạng thái từng sinh viên. Dùng **Làm mới** để tải tiến độ mới nhất.
- **Sinh viên → Lớp của tôi** chọn lớp và đề được giao. Đồng hồ làm bài dừng ở hạn nộp hoặc khi hết
  thời lượng của đề, tùy thời điểm nào đến trước. Server vẫn dùng khoảng gia hạn gửi bài hiện có để xử lý
  chậm trễ mạng sau khi màn hình đã khóa đáp án.
- Nếu một sinh viên thuộc hai lớp cùng được giao một đề, lượt thi và kết quả được dùng chung cho đề đó.

### Bảng điểm và công bố kết quả

Áp dụng migration công bố sau migration giao đề trên máy chủ MySQL.

```powershell
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_exam_publications.sql"
```

Trong **Giáo viên → Giao đề và tiến độ**, chọn một dòng lớp để xem bảng điểm và xuất toàn bộ
bảng điểm của lớp đó sang CSV. Mục **Công bố kết quả** áp dụng cho mọi lớp được giao cùng một
đề. Giáo viên chọn thời điểm mở điểm và thời điểm mở đáp án, lời giải theo giờ Việt Nam (UTC+7).
Khi giao đề, mục **Công bố điểm** có hai lựa chọn. **Hiện điểm ngay khi nộp bài** cho sinh viên
xem điểm và số câu đúng ngay khi Server xác nhận bài nộp. Giáo viên công bố đáp án và lời giải riêng.
**Chờ giáo viên công bố** giữ điểm ẩn cho đến khi giáo viên công bố hoặc đặt lịch trong **Công bố kết quả**.
Khi bỏ trống thời điểm, điểm mở ngay, còn đáp án và lời giải mở khi hết hạn thi và khoảng gửi bài.
Giáo viên có thể lưu lời giải cho từng câu trước khi công bố.

Sinh viên xem các phần đã công bố tại **Lịch sử bài thi** và bấm đúp vào bài đã nộp để xem chi tiết.
Đề công khai tiếp tục trả điểm ngay sau khi nộp.

## Nhật ký máy chủ

Áp dụng migration sau trong cơ sở dữ liệu QuizApp, rồi khởi động lại Server và Client.

```powershell
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_server_journal.sql"
```

Trong **Admin → Nhật ký máy chủ**, tab **Kết nối tài khoản** hiển thị thời gian vào, thời gian ra
và lý do kết thúc cho từng lượt kết nối đã xác thực. Nếu Client kết nối lại bằng phiên còn hiệu lực,
một lượt mới bắt đầu khi server nhận yêu cầu xác thực đầu tiên trên kết nối mới.
Tab **Sự kiện máy chủ** hiển thị lúc server khởi động hoặc dừng, kết nối TCP, đăng nhập, đăng xuất
và lỗi kết nối. Dữ liệu được lưu trong MySQL, giờ hiển thị là giờ Việt Nam (UTC+7).
Phiên bị gián đoạn khi server dừng đột ngột có thể thiếu giờ ra. Nhật ký bắt đầu ghi từ khi
server chạy với bản cập nhật này.

## Báo cáo sự cố và vận hành hệ thống

Áp dụng migration sau khi đã cập nhật cơ sở dữ liệu lớp học và giao đề, rồi khởi động lại Server và Client.

```bash
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_admin_support.sql"
```

- Giáo viên và sinh viên mở **Báo cáo sự cố** để gửi báo cáo, chọn đề hoặc lớp liên quan nếu có và xem phản hồi. Sinh viên còn có thể gửi từ **Lịch sử bài thi** với đề đã chọn.
- Admin mở **Báo cáo sự cố** để kiểm tra lượt thi và thời điểm server nhận bài, phản hồi người gửi và cập nhật trạng thái.
- **Vận hành hệ thống** tự làm mới mỗi 5 giây. Màn hình hiển thị kỳ thi đang mở, lượt thi mất tín hiệu từ 30 giây, yêu cầu nộp bài bị server trả lỗi trong 24 giờ gần nhất và báo cáo chưa xử lý xong. Mỗi lần gửi lại bị lỗi được tính riêng.

## Môn học và giám sát

- Ba môn ban đầu là dữ liệu mẫu. **Giáo viên → Ngân hàng câu hỏi → Thêm môn học** tạo môn do giáo viên đang đăng nhập phụ trách. Môn mới xuất hiện trong Ngân hàng câu hỏi và trong danh sách chọn khi tạo đề.
- Màn hình thi phóng to trong vùng làm việc Windows, giữ nút **X** và Taskbar. Rời cửa sổ từ 2,5 giây tạo cảnh báo. Các cảnh báo hiện giữa màn hình, có nút **Tiếp tục làm bài**. [Giám sát cửa sổ và heartbeat](docs/ANTI_CHEAT_PHASE1.md)
- Đề yêu cầu webcam có bước kiểm tra trước khi thi. Camera phát hiện thiếu khuôn mặt, nhiều khuôn mặt, ảnh khó quan sát và mất tín hiệu. YuNet theo dõi hướng đầu và YOLOX nhận diện điện thoại theo nhiều góc. [Giám sát camera](docs/ANTI_CHEAT_PHASE2_CAMERA.md)
- Với đề bật **Bắt buộc lưu ảnh bằng chứng**, học viên chấp nhận điều kiện khi bật camera. Ảnh cảnh báo được gửi qua TLS và giáo viên phụ trách bấm **👁** để xem. [Cài TLS, tải mô hình điện thoại và demo hai Client](docs/CAMERA_EVIDENCE.md)

### Cài hỗ trợ webcam trên máy học viên

```powershell
python -m pip install --only-binary=:all: -r requirements-camera.txt
```

Trên Windows, bật quyền truy cập camera cho ứng dụng desktop trong **Settings → Privacy & security → Camera**. Để nhận diện điện thoại, tải thêm mô hình ONNX theo [hướng dẫn ảnh bằng chứng](docs/CAMERA_EVIDENCE.md#cảnh-báo-điện-thoại). Với Python Launcher trên Windows, có thể dùng `py` thay cho `python`.

## 👤 Tài khoản mặc định

| Vai trò | Username | Password |
|---------|----------|----------|
| Admin | admin | admin123 |
| Giáo viên | teacher1 | admin123 |
| Giáo viên | teacher2 | admin123 |
| Sinh viên | student1 | admin123 |
| Sinh viên | student2 | admin123 |
| Sinh viên | student3 | admin123 |

> **Lưu ý**: Mật khẩu mặc định khi reset bởi Admin là `123456`

## 📁 Cấu trúc dự án

```
QuizApp/
├── common/                 # Module dùng chung
│   ├── protocol.py         # TCP protocol (length-prefix + JSON)
│   └── models.py           # Data models
├── server/                 # Module server
│   ├── main.py             # Entry point server
│   ├── client_handler.py   # Xử lý từng client
│   ├── database.py         # Kết nối MySQL
│   ├── dao/                # Data Access Objects
│   │   ├── user_dao.py
│   │   ├── subject_dao.py
│   │   ├── question_dao.py
│   │   ├── exam_dao.py
│   │   └── result_dao.py
│   └── service/            # Business Logic
│       ├── auth_service.py
│       ├── user_service.py
│       ├── question_service.py
│       └── exam_service.py
├── client/                 # Module client
│   ├── main.py             # Entry point client
│   ├── network.py          # Kết nối TCP server
│   └── ui/                 # Giao diện
│       ├── login_frame.py
│       ├── admin/          # Dashboard Admin
│       ├── teacher/        # Dashboard Giáo viên
│       └── student/        # Dashboard Sinh viên
├── database/
│   └── schema.sql          # Database schema + dữ liệu mẫu
├── config.ini              # Cấu hình
├── requirements.txt        # Dependencies
└── README.md
```

## 🔌 Giao thức TCP

Mỗi message được đóng gói: `[4 bytes length][JSON payload]`

**Request**: `{"command": "LOGIN", "token": "...", "data": {...}}`

**Response**: `{"status": "SUCCESS/ERROR", "message": "...", "data": ...}`

## 👥 Tác giả

- Thành viên 1 - MSSV
- Thành viên 2 - MSSV
