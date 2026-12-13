# Giai đoạn 2 · Giám sát camera

## Cài đặt và migration

Với cơ sở dữ liệu đã có giám sát camera và bảng `proctoring_events`, chạy [add_camera_head_turn.sql](../database/migrations/add_camera_head_turn.sql) để bổ sung sự kiện quay đầu. Với cơ sở dữ liệu mới, xem [hướng dẫn cài đặt](../README.md). Dùng tên cơ sở dữ liệu và tài khoản MySQL của bạn.

```powershell
mysql -u root -p --database=quiz_app --execute="SOURCE database/migrations/add_camera_head_turn.sql"
py -m pip install -r requirements.txt
py -m pip install --only-binary=:all: -r requirements-camera.txt
py -m server.main
```

Chỉ máy học viên thi bằng camera cần OpenCV. Client dùng YuNet trong `models/face_detection_yunet_2023mar.onnx`. Có thể chọn đường dẫn khác qua `QUIZ_FACE_MODEL`. Nếu YuNet không dùng được, Client chuyển sang Haar Cascade đi kèm OpenCV để đếm khuôn mặt và dừng nhận diện quay đầu. Có thể chỉ định tệp Haar bằng `QUIZ_CAMERA_CASCADE`.

Máy chủ chỉ gửi ngưỡng quay đầu nếu cột `proctoring_events.event_type` hỗ trợ `CAMERA_HEAD_TURNED`. Khi kết nối máy chủ cũ không gửi hai ngưỡng mới, Client dùng ngưỡng điện thoại 2 giây và tắt cảnh báo quay đầu.

## Chạy hai Client

Camera có thể nhận diện thêm điện thoại khi máy học viên đã cài mô hình YOLOX. Xem [cách tải mô hình, migration và cấu hình TLS](CAMERA_EVIDENCE.md#cảnh-báo-điện-thoại).

```powershell
py -m client.main
```

1. Giáo viên tạo đề trong **Quản lý đề thi**, chọn **Yêu cầu camera khi thi**, giữ hoặc đổi các ngưỡng rồi mở đề. Chọn đề đó ở **Giám sát kỳ thi**.
2. Học viên chọn đề, xác nhận giám sát rồi bấm **Đồng ý bật camera** trong hộp kiểm tra. Camera mặc định có chỉ số 0. Có thể nhập chỉ số khác và chọn **Thử lại / đổi thiết bị**. Khi preview đủ sáng và có đúng một khuôn mặt, nút **Bắt đầu thi** được bật.
3. Trong lượt thi, thử rời khung hình, đưa thêm người vào khung, giảm ánh sáng hoặc ngắt webcam theo các ngưỡng bên dưới. Kiểm tra chỉ báo bên học viên, cột **Camera** và lịch sử bên giáo viên. Khi đã khôi phục thiết bị, Client tự thử kết nối lại hoặc học viên có thể bấm **Kết nối lại**.
4. Học viên nộp bài. Đối chiếu điểm, đáp án và trạng thái camera **Đã dừng** trên Dashboard.

Trên Windows, vào **Settings → Privacy & security → Camera**. Bật **Camera access** và **Let desktop apps access your camera**. Đóng ứng dụng khác đang giữ webcam nếu cần. Nếu không đồng ý hoặc không có thiết bị, quay lại danh sách đề và liên hệ giáo viên để được hướng dẫn. [Microsoft Support](https://support.microsoft.com/en-us/windows/privacy/windows-camera-microphone-and-privacy)

Trên Ubuntu/Linux, chạy bằng `python3` trong môi trường có Tk và wheel OpenCV tương thích. Kiểm tra quyền truy cập thiết bị camera, ví dụ `/dev/video0`. Quy trình desktop Linux chưa được xác minh trong đợt này.

## Kiểm tra hướng đầu

Nhìn thẳng để camera lấy mốc, rồi nghiêng đầu sang trái hoặc phải. Màn hình xem trước báo tư thế ngay tại máy và không ghi sự kiện. Trong lượt thi, thanh camera hiển thị thời gian phát hiện. Sau 4 giây, học viên nhận cảnh báo và giáo viên thấy sự kiện trong lịch sử. Nếu thanh camera báo máy chủ chưa bật cảnh báo hướng đầu, kiểm tra tên cơ sở dữ liệu trong `config.ini` và migration ở trên.

Client đo góc đường nối hai mắt so với mốc nhìn thẳng. Từ 15° trở lên, bộ theo dõi coi đầu đang nghiêng. Khi góc giảm về 10° trở xuống, trạng thái nghiêng kết thúc. Đây là góc ước lượng từ ảnh. Phép đo độ lệch mũi theo trục hai mắt vẫn dùng riêng cho động tác quay mặt.

## Kiến trúc và sự kiện

Thuật toán từ DACS4 chạy trên ba luồng riêng cho thu hình, phân tích khuôn mặt và phát hiện điện thoại. Client lấy khung mới nhất để phân tích, kiểm tra khuôn mặt khoảng 3 lần mỗi giây và coi mẫu cũ quá 2,5 giây là mất tín hiệu. Màn hình xem trước chỉ xử lý tại máy học viên. Khi thi, Client đo thời lượng bằng đồng hồ đơn điệu và gửi sự kiện qua kết nối TCP hiện có.

YuNet dùng điểm tin cậy từ 0,85 để đếm mặt. Với khuôn mặt nghiêng, Client còn xét các mốc mắt, mũi, miệng từ điểm 0,70. Hãy nhìn thẳng khi kiểm tra camera để lấy mốc trung tâm từ ít nhất ba mẫu ổn định trong tối thiểu 0,65 giây. Một góc nghiêng rõ rệt vẫn có thể được nhận diện trước khi hiệu chỉnh. Khi mất mốc tạm thời, khoảng cách giữa hai mẫu quay đầu tối đa là 0,85 giây để tính cùng một đợt.

| Sự kiện | Điều kiện mặc định |
| --- | --- |
| `CAMERA_NO_FACE` | Không thấy khuôn mặt trong 10 giây liên tục |
| `CAMERA_MULTIPLE_FACES` | Từ hai khuôn mặt trong 3 giây liên tục, kèm số khuôn mặt |
| `CAMERA_DISCONNECTED` | Mất tín hiệu 5 giây liên tục. Bản ghi cũ có thời lượng 0 biểu thị học viên đã rút quyền từ Client cũ |
| `CAMERA_OBSTRUCTED` | Ảnh ít tương phản hoặc quá tối và không phát hiện được mặt trong 10 giây liên tục |
| `CAMERA_HEAD_TURNED` | Nghiêng đầu về phía vai hoặc quay mặt sang bên liên tục ít nhất 4 giây. Nhìn thẳng ổn định 1 giây để bắt đầu đợt mới |
| `CAMERA_PHONE_DETECTED` | Phát hiện điện thoại trên các khung liên tiếp trong ít nhất 0,2 giây |
| `CAMERA_RECOVERED` | Sau một cảnh báo, ảnh đủ điều kiện và có một khuôn mặt ổn định trong ít nhất 1 giây. Sự kiện thông tin này không làm tăng số cảnh báo |

Giáo viên cấu hình bốn ngưỡng thời gian khi tạo đề, từ 1 đến 300 giây. Có thể hiệu chỉnh chất lượng ảnh trên Client bằng biến môi trường `QUIZ_CAMERA_MIN_BRIGHTNESS` và `QUIZ_CAMERA_MIN_CONTRAST`. Giá trị mặc định lần lượt là 35 và 9, trên thang pixel 0–255.

Không có command TCP mới. `START_EXAM_ATTEMPT` nhận thêm cờ `camera_ready` và trả ngưỡng. `REPORT_EXAM_EVENT` nhận các loại trên, chỉ chấp nhận metadata cho sự kiện camera và giới hạn 10 sự kiện camera trong 10 giây mỗi lượt. UUID trùng được xác nhận mà không ghi lại. Header TCP 4 byte được giữ nguyên. Server từ chối request lớn hơn 32 MiB.

## Quyền riêng tư và giới hạn

Camera bật sau khi học viên đồng ý. Client dừng camera khi hủy bước kiểm tra, mở lượt thi thất bại, hết giờ, nộp thành công, hoặc đóng ứng dụng. Nếu quyền camera bị thu hồi ở cấp hệ điều hành, Client xử lý như mất tín hiệu. Worker gọi release khi thao tác đọc native trả về. Nếu driver bị treo, giao diện vẫn chạy và ghi nhận mất tín hiệu, còn việc giải phóng thiết bị có thể chậm đến khi driver trả về hoặc tiến trình kết thúc.

Chế độ mặc định chỉ gửi metadata. Cảnh báo điện thoại và quay đầu được ghi riêng, không thay đổi trạng thái kết nối hay số mặt. Các đề có chính sách lưu ảnh riêng dùng quy trình đồng ý trong [Ảnh bằng chứng camera](CAMERA_EVIDENCE.md). Ánh sáng, góc mặt, kính và chuyển động có thể ảnh hưởng kết quả. `camera_ready` là xác nhận từ Client, không phải chứng thực phần cứng. Giáo viên xem xét ngữ cảnh trước khi đánh giá các cảnh báo.

## Kiểm thử

```powershell
py -m unittest discover -s tests -p "test_camera*.py" -v
$env:QUIZ_TEST_DESKTOP = '1'
$env:QUIZ_TEST_DATABASE = '1'
py -m unittest discover -s tests -v
```

Bộ test desktop dùng Tk và camera giả. Bộ test TCP dùng MariaDB hoặc MySQL cục bộ và tạo một schema kiểm thử riêng. Kiểm thử webcam thật gồm mở preview sau khi đồng ý, rút thiết bị trong lượt thi, kết nối lại và xác nhận đèn camera tắt sau khi nộp. Cần thực hiện các bước này trên máy có webcam và được phép truy cập.
