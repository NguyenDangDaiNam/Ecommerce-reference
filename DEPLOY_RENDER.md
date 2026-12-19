# Hướng dẫn Deploy OldShop miễn phí 24/7 trên Render (Blueprint)

Dự án đã có sẵn file [`render.yaml`](./render.yaml) để dựng đồng bộ 3 dịch vụ trên Render (region **Singapore**):
1. **`oldshop-c2c-db`** — PostgreSQL 16 (Free)
2. **`oldshop-c2c-api`** — FastAPI Backend Docker (Free, tự động khởi tạo `init.sql` và ảnh mẫu lần đầu)
3. **`oldshop-c2c-web`** — Angular Frontend Static Site (Free, CDN nhanh, không ngủ)

---

## Cách deploy (4 bước bấm chuột, ~5 phút)

1. Truy cập [https://dashboard.render.com](https://dashboard.render.com) và đăng nhập bằng **GitHub**.
2. Bấm **New +** → chọn **Blueprint**.
3. Chọn repository **`NguyenDangDaiNam/Ecommerce-reference`** (nhánh `main`) → Render tự đọc file `render.yaml`.
4. Bấm **Apply** (hoặc **Deploy Blueprint**) và đợi khoảng **4–6 phút** để cả 3 dịch vụ chuyển sang trạng thái **Live**.

---

## Kiểm tra nhỏ nếu Render tự đổi tên miền (thêm hậu tố ngẫu nhiên)

Mở danh sách dịch vụ trên Render xem URL thật:
* Nếu URL **Frontend** khác `https://oldshop-c2c-web.onrender.com` → vào `oldshop-c2c-api` → **Environment** → sửa `CORS_ORIGINS` đúng bằng URL Frontend (không có dấu `/` cuối) → bấm **Save & Deploy**.
* Nếu URL **Backend** khác `https://oldshop-c2c-api.onrender.com` → vào `oldshop-c2c-web` → **Environment** → sửa `API_ORIGIN` đúng bằng URL Backend (không có dấu `/` cuối) → bấm **Manual Deploy → Deploy latest commit**.

---

## Tài khoản đăng nhập demo (có sẵn sau khi DB khởi tạo)

* **Admin:** `admin@oldshop.com` / `admin123`
* **Kiểm duyệt viên (Mod 1):** `mod1@oldshop.com` / `mod123`
* **Người dùng / Người bán 1:** `user1@gmail.com` / `user123`
* **Người dùng / Người bán 2:** `user2@gmail.com` / `user123`

---

## 2 lưu ý quan trọng của gói Free

1. **Ngủ sau 15 phút không truy cập:** Backend `oldshop-c2c-api` sẽ tự tạm nghỉ; lần đầu mở lại mất khoảng **30–45 giây** để khởi động (các thao tác sau chạy mượt bình thường).
2. **File ảnh & hạn 30 ngày của DB Free:**
   * Các ảnh mẫu có sẵn sẽ tự được chép lại mỗi lần container khởi động, nhưng **ảnh mới upload qua web** trên gói Free sẽ mất khi redeploy lại container.
   * Render PostgreSQL gói **Free** có hạn **30 ngày**. Nếu muốn giữ DB miễn phí lâu dài hơn 30 ngày, bạn có thể tạo DB miễn phí trên [Neon.tech](https://neon.tech) rồi dán connection string (`postgresql://...`) vào biến `DATABASE_URL` của `oldshop-c2c-api` và bấm Redeploy — backend sẽ tự chạy `init.sql` nạp toàn bộ bảng và dữ liệu mẫu vào Neon.
