# Hệ Thống Chấm Công & Quản Lý Lịch Làm Việc (Python + Angular)

Ứng dụng web chấm công tối ưu thao tác nhanh trên điện thoại cho công nhân, duyệt công tại chỗ cho nhóm trưởng và tổng hợp xuất bảng công Excel tính lương cho Admin.

## Cấu trúc dự án

- `backend/`: Python **FastAPI** + **SQLite** + **openpyxl** (xuất Excel).
- `frontend/`: **Angular 18** (Standalone Components, giao diện mobile-first).

## Chức năng chính theo vai trò

1. **Công nhân (`worker`)**:
   - Chấm công vào/ra bằng 1 nút bấm kèm GPS (kiểm tra bán kính địa điểm) hoặc mã QR động đổi mỗi 30 giây.
   - Xem bảng công cá nhân, giờ làm, giờ tăng ca (OT) và số ngày phép năm còn lại.
   - Xem lịch làm việc được phân ca.
   - Gửi đơn xin nghỉ phép, đăng ký tăng ca, báo quên chấm công, xin đổi thiết bị.
   - Thông báo & xác nhận đồng ý sử dụng GPS / thiết bị.
2. **Nhóm trưởng (`leader`)**:
   - Theo dõi trạng thái nhóm trong ngày: đã đến, đi trễ, nghỉ phép, chưa chấm công.
   - Chấm công hộ công nhân không có điện thoại (lưu người chấm hộ & lý do).
   - Duyệt đơn của công nhân và xác nhận bảng công cuối ngày.
   - Phân ca làm việc cho công nhân trong nhóm.
3. **Admin (`admin`)**:
   - Quản lý nhân viên, tổ/nhóm, ca làm, địa điểm GPS, ngày lễ, gỡ gắn thiết bị.
   - Cấu hình quy tắc đi trễ, về sớm, làm tròn giờ, hệ số tăng ca, bật/tắt GPS & gắn thiết bị.
   - Khóa/mở khóa bảng công theo tháng, **xuất Excel (`.xlsx`)** và xem lịch sử chỉnh sửa (Audit Log).
   - Hiển thị mã QR động đặt tại cổng.

## Hướng dẫn chạy

### 1. Chạy Backend (Python FastAPI)
```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 2. Chạy Frontend (Angular)
```bash
cd frontend
npm start
```
Mở trình duyệt tại: `http://localhost:4200`

## Tài khoản demo (mật khẩu chung: `123456`)
- **Công nhân**: `worker1` (hoặc `worker2`, `worker3`, `worker4`)
- **Nhóm trưởng**: `leader1` (Tổ Cơ Khí A), `leader2` (Tổ Đóng Gói B)
- **Admin**: `admin`
