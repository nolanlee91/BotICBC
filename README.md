# Bot ICBC — Săn lịch thi lái xe

Bot theo dõi lịch thi Road Test của ICBC (British Columbia) và gửi thông báo
Telegram ngay khi có người hủy hoặc dời lịch, để bạn giành slot sớm hơn.

ICBC không có tính năng thông báo. Khi ai đó hủy, slot lặng lẽ quay lại kho
trống và ai vào web trước thì lấy — thường chỉ tồn tại vài phút. Bot gọi API
ICBC mỗi 60 giây, so sánh với lần trước, thấy slot mới thì bắn Telegram.

---

## Trạng thái

Bot đã hoạt động, đã kiểm chứng thật với API ICBC.

- Đăng nhập ICBC: OK
- Đọc danh sách slot: OK
- Gửi Telegram: OK
- Deploy Railway: chạy 24/7

---

## Cấu trúc

| File | Vai trò |
|---|---|
| `main.py` | Toàn bộ bot: login, đọc lịch, lọc, gửi Telegram |
| `get_chat_id.py` | Tiện ích lấy `TELEGRAM_CHAT_ID` |
| `.env.example` | Mẫu biến môi trường |
| `requirements.txt` | `requests`, `python-dotenv` |
| `railway.toml` | Cấu hình deploy Railway |

---

## Cài đặt trên máy mới

```bash
git clone https://github.com/nolanlee91/BotICBC.git
cd BotICBC
```

Cài thư viện (Windows dùng `py -3`, macOS/Linux dùng `python3`):

```bash
py -3 -m pip install -r requirements.txt
```

Tạo file `.env` từ mẫu:

```bash
copy .env.example .env      # Windows
cp .env.example .env        # macOS/Linux
```

Rồi điền giá trị thật vào `.env`.

> **Lấy giá trị thật ở đâu:** repo này public nên không lưu thông tin cá nhân.
> Nếu đã deploy Railway, mở **Railway → project → Variables**, toàn bộ 9 biến
> nằm sẵn ở đó, copy về `.env` là xong.

---

## Biến môi trường

| Biến | Bắt buộc | Ý nghĩa |
|---|---|---|
| `ICBC_LAST_NAME` | có | Họ trên bằng lái, viết HOA |
| `ICBC_LICENSE` | có | Số bằng lái BC |
| `ICBC_KEYWORD` | có | Keyword đăng nhập ICBC |
| `ICBC_EXAM_TYPE` | có | `5-R-1` = Class 5, `7-R-1` = Class 7 |
| `ICBC_LOCATION` | có | Một phần tên địa điểm, vd `Burnaby`. Để trống = tất cả |
| `SEARCH_FROM` | không | Ngày bắt đầu tìm. **Để trống = hôm nay** (nên để trống) |
| `SEARCH_TO` | có | Ngày kết thúc. Đặt **ngay trước** ngày thi hiện tại |
| `TELEGRAM_TOKEN` | có | Token từ @BotFather |
| `TELEGRAM_CHAT_ID` | có | ID chat Telegram của bạn |
| `CHECK_INTERVAL` | không | Giây giữa mỗi vòng, mặc định `60` |
| `MAX_SLOTS_SHOWN` | không | Số slot hiện trong 1 tin, mặc định `5` |
| `HEARTBEAT_HOURS` | không | Gửi tin "còn sống" mỗi N giờ, mặc định `6`. `0` = tắt |

### `SEARCH_TO` — biến quan trọng nhất

Đặt bằng **ngày trước lịch thi bạn đang giữ**. Ví dụ lịch hiện tại là
14/10/2026 thì đặt `SEARCH_TO=2026-10-13`. Như vậy bot chỉ báo slot **sớm hơn**
lịch hiện có, không spam bạn về những slot muộn hơn.

### Lấy `TELEGRAM_CHAT_ID`

Cách 1 — nhanh và chắc chắn: nhắn `/start` cho **@userinfobot** trên Telegram,
nó trả về `Id: 123456789`. Với chat riêng tư, ID này chính là `chat_id`.

Cách 2: nhắn `hi` cho bot của bạn rồi chạy `py -3 get_chat_id.py`. Script tự
ghi kết quả vào `.env`. Telegram chỉ giữ tin nhắn 24 giờ nên nhắn xong chạy luôn.

---

## Chạy

**Local:**

```bash
py -3 main.py
```

Phải để máy mở và giữ cửa sổ terminal. Tắt máy là bot chết.

**Railway (24/7, khuyến nghị):**

1. Kết nối repo với Railway
2. `Settings → Variables` → điền toàn bộ biến bắt buộc ở bảng trên
3. Railway tự deploy mỗi khi có commit mới trên `main`

`railway.toml` đã cấu hình sẵn NIXPACKS + `python main.py` + tự restart tối đa
10 lần khi lỗi.

---

## Bạn sẽ nhận được gì

| Khi nào | Nội dung |
|---|---|
| Khởi động | `🤖 Bot ICBC đã khởi động!` kèm khoảng ngày và địa điểm |
| Mỗi `HEARTBEAT_HOURS` giờ | `💓 Bot vẫn đang chạy` — để biết nó chưa chết |
| Có slot mới | `🎉 Có N slot mới tại <địa điểm>` kèm ngày giờ và link đặt |

Bot **im lặng là bình thường** — nghĩa là chưa ai hủy lịch. Nó chỉ lên tiếng
khi phát hiện slot mới trong khoảng ngày bạn đặt.

Khi nhận báo, vào ICBC bấm **Reschedule appointment**, **không** bấm Cancel —
cancel là mất luôn lịch đang giữ mà chưa chắc đặt được slot mới.

---

## API ICBC (ghi chú kỹ thuật)

Base URL: `https://onlinebusiness.icbc.com/deas-api/v1`

### Đăng nhập

```
PUT /webLogin/webLogin
body: {"drvrLastName": "...", "licenceNumber": "...", "keyword": "..."}
```

Token trả về ở **response header** `Authorization: Bearer eyJ...`, **không**
nằm trong body. Body chỉ chứa thông tin tài khoản — nhưng body này hữu ích:

- `eligibleExams[].code` — mã loại thi hợp lệ, dùng cho `ICBC_EXAM_TYPE`
- `eligibleExams[].eed` — ngày sớm nhất bạn được phép thi
- `webAappointments[].posId` — **posId thật của địa điểm bạn đã đặt**
- `maxofMaxBookingDays` — 180

### Lấy lịch trống

```
POST /web/getAvailableAppointments
headers: Authorization: <token lấy ở trên>
body: {
  "aPosID": 2, "examType": "5-R-1", "examDate": "2026-08-01",
  "ignoreReserveTime": "false",
  "prfDaysOfWeek": "[0,1,2,3,4,5,6]", "prfPartsOfDay": "[0,1]",
  "lastName": "...", "licenseNumber": "..."
}
```

Trả về mảng tối đa **48 slot** (`webMaxSlots`), mỗi phần tử:

```json
{
  "appointmentDt": {"date": "2026-10-15", "dayOfWeek": "Thursday"},
  "startTm": "08:35", "endTm": "09:10",
  "posId": 2, "resourceId": 19859,
  "dlExam": {"code": "5-R-1", "description": "5-R-ROAD"},
  "signature": "eyJ..."
}
```

Lưu ý: API **vẫn trả về slot của hôm nay dù giờ đã trôi qua**, nên bot phải tự
lọc bỏ slot quá khứ.

### posId địa điểm

| Địa điểm | posId | Trạng thái |
|---|---|---|
| Burnaby — 3880 Lougheed Hwy | `2` | Đã xác minh |
| Các nơi khác | ? | Chưa xác minh, đang comment trong `main.py` |

Cách tìm posId đúng: đăng nhập, đọc `webAappointments[].posId` trong response
body. Hoặc mở DevTools trên web ICBC và xem request `getAvailableAppointments`.

---

## Lỗi thường gặp

**`Đăng nhập thất bại`** — sai `ICBC_LAST_NAME` / `ICBC_LICENSE` /
`ICBC_KEYWORD`. Họ phải viết HOA. Thử đăng nhập tay trên web ICBC để đối chiếu.

**`404` khi lấy lịch** — sai endpoint. Đúng là `/web/getAvailableAppointments`.

**Luôn báo `không có lịch` dù web có slot** — thường do `aPosID` sai, hoặc
`SEARCH_TO` quá gần, hoặc `ICBC_EXAM_TYPE` không khớp loại thi đã đăng ký.

**Không nhận được tin Telegram** — kiểm tra `TELEGRAM_CHAT_ID`, và nhớ phải bấm
**Start** trong khung chat với bot ít nhất một lần.

**Railway không có log** — `main.py` đã tắt buffer stdout. Nếu vẫn trống, vào
Railway bấm **Redeploy** thủ công.

**Bị chặn / lỗi 429** — `CHECK_INTERVAL` quá thấp. ICBC chạy sau Cloudflare.
Đừng để dưới 30 giây; 60 là mức an toàn.

---

## Bảo mật

- `.env` và file ảnh đã bị `.gitignore` chặn — **đừng bao giờ commit chúng**.
  Repo này public.
- Ảnh chụp màn hình ICBC chứa số bằng lái, email, số điện thoại.
- Lỡ để lộ token Telegram thì nhắn `/revoke` cho @BotFather để lấy token mới.

---

## Giới hạn

- Bot chỉ **báo**, không tự đặt lịch. Bạn phải vào đặt tay.
- Slot hot bị lấy trong 1–5 phút, nên bật thông báo có âm thanh cho chat bot.
- API trả tối đa 48 slot tính từ `examDate`, đủ cho mục đích tìm slot sớm nhất.
