import os
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

# Giờ Vancouver - server Railway chạy UTC (nhanh hơn 7-8 tiếng),
# nếu dùng giờ server để so sánh thì slot trong ngày sẽ bị coi là "đã qua giờ".
VANCOUVER_TZ = ZoneInfo("America/Vancouver")

def vancouver_now():
    """Giờ hiện tại ở Vancouver (naive, để so sánh với giờ slot ICBC trả về)."""
    return datetime.now(VANCOUVER_TZ).replace(tzinfo=None)

# Không đệm stdout, nếu không log sẽ không hiện trên Railway
try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

# Nạp .env khi chạy local (trên Railway thì dùng Variables, không cần file này)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ============================================================
# CẤU HÌNH - Điền thông tin của bạn vào .env
# ============================================================
LAST_NAME       = os.getenv("ICBC_LAST_NAME", "NGUYEN")
LICENSE_NUMBER  = os.getenv("ICBC_LICENSE", "1234567")
KEYWORD         = os.getenv("ICBC_KEYWORD", "your_keyword")
ICBC_LOCATION   = os.getenv("ICBC_LOCATION", "")  # Tên địa điểm đã đăng ký, để trống = check tất cả

# Loại bài thi. Class 5 road test = "5-R-1", Class 7 (novice) = "7-R-1"
EXAM_TYPE       = os.getenv("ICBC_EXAM_TYPE", "5-R-1")

# Khoảng thời gian muốn tìm lịch (YYYY-MM-DD).
# SEARCH_TO nên đặt NGAY TRƯỚC ngày thi hiện tại của bạn — chỉ báo slot sớm hơn.
SEARCH_FROM     = os.getenv("SEARCH_FROM") or vancouver_now().date().isoformat()
SEARCH_TO       = os.getenv("SEARCH_TO") or (vancouver_now().date() + timedelta(days=90)).isoformat()

# Telegram
TELEGRAM_TOKEN  = os.getenv("TELEGRAM_TOKEN", "123456:ABC-your-bot-token")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "your_chat_id")

# Check mỗi bao nhiêu giây (60s là ổn, đừng để quá ngắn sẽ bị block)
CHECK_INTERVAL  = int(os.getenv("CHECK_INTERVAL", "60"))

# Số slot tối đa hiển thị trong 1 tin nhắn (tin nhắn liệt kê toàn bộ
# slot đang trống, vượt quá số này thì gộp thành "... và N slot nữa")
MAX_SLOTS_SHOWN = int(os.getenv("MAX_SLOTS_SHOWN", "20"))

# Gửi tin "bot vẫn sống" mỗi bao nhiêu giờ (0 = tắt)
HEARTBEAT_HOURS = float(os.getenv("HEARTBEAT_HOURS", "6"))

# ============================================================
# DANH SÁCH ĐỊA ĐIỂM THI - Vancouver area
# ============================================================
# Tìm thêm location ID: mở DevTools khi dùng ICBC website,
# xem network request đến /appointment/availableappointments
LOCATIONS = {
    # ĐÃ XÁC MINH bằng API (posId lấy từ booking thật):
    "Burnaby (3880 Lougheed Hwy)": 2,

    # posId lấy từ repo gốc, CHƯA xác minh bằng booking thật.
    # Khi bot báo slot đầu tiên, đối chiếu với trang ICBC xem có đúng
    # là lịch của điểm này không rồi hẵng tin hẳn.
    "Point Grey (4126 Macdonald St, Vancouver)": 9,

    # CHƯA XÁC MINH - id lấy từ repo gốc, có thể sai.
    # Bỏ comment và kiểm tra trước khi dùng.
    # "Vancouver (Kingsway)"    : 275,
    # "New Westminster"         : 93,
    # "Surrey"                  : 11,
    # "Richmond"                : 271,
    # "North Vancouver"         : 269,
    # "Coquitlam"               : 270,
}

# ============================================================
# API ICBC
# ============================================================
BASE_URL = "https://onlinebusiness.icbc.com/deas-api/v1"
BOOKING_URL = "https://onlinebusiness.icbc.com/webdeas-ui/home"

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

def login():
    """Đăng nhập vào ICBC, lấy access token."""
    url = f"{BASE_URL}/webLogin/webLogin"
    payload = {
        "drvrLastName": LAST_NAME,
        "licenceNumber": LICENSE_NUMBER,
        "keyword": KEYWORD,
    }
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    resp = requests.put(url, json=payload, headers=headers, timeout=15)
    if resp.status_code != 200:
        # Kèm body vào lỗi để biết lý do (sai keyword, bị chặn, API đổi...)
        raise ValueError(f"Đăng nhập thất bại (HTTP {resp.status_code}): {resp.text[:200]}")

    # ICBC trả token ở response header "Authorization: Bearer eyJ...",
    # KHÔNG phải trong body. Body chỉ chứa thông tin tài khoản.
    token = resp.headers.get("Authorization")
    if not token:
        data = resp.json()
        token = data.get("auth")  # fallback phòng khi API đổi
    if not token:
        raise ValueError(f"Đăng nhập thất bại, không tìm thấy token. Body: {resp.text[:300]}")

    print(f"[{now()}] Đăng nhập thành công")
    return token

def slot_date(appt):
    """Ngày của slot, dạng YYYY-MM-DD."""
    return (appt.get("appointmentDt") or {}).get("date", "")

def slot_time(appt):
    """Giờ của slot, dạng HH:MM. API trả về ở startTm hoặc appointmentDt.time."""
    raw = appt.get("startTm") or (appt.get("appointmentDt") or {}).get("time") or ""
    return raw[:5]

def slot_key(pos_id, appt):
    return f"{pos_id}_{slot_date(appt)}_{slot_time(appt)}"

def slot_is_future(appt, reference):
    """True nếu slot còn ở tương lai. Không parse được thì giữ lại cho chắc."""
    try:
        return datetime.strptime(
            f"{slot_date(appt)} {slot_time(appt)}", "%Y-%m-%d %H:%M"
        ) > reference
    except ValueError:
        return True

def get_appointments(token, pos_id):
    """Lấy danh sách lịch trống tại một địa điểm, đã lọc theo ngày và sắp xếp."""
    url = f"{BASE_URL}/web/getAvailableAppointments"
    headers = {
        "Content-Type": "application/json",
        "Authorization": token,
        "User-Agent": USER_AGENT,
    }
    payload = {
        "aPosID": pos_id,
        "examType": EXAM_TYPE,
        "examDate": SEARCH_FROM,
        "ignoreReserveTime": "false",
        "prfDaysOfWeek": "[0,1,2,3,4,5,6]",  # Tất cả các ngày trong tuần
        "prfPartsOfDay": "[0,1]",             # Sáng và chiều
        "lastName": LAST_NAME,
        "licenseNumber": LICENSE_NUMBER,
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=15)

    # Token ICBC chỉ sống 30 phút. Hết hạn thì ICBC trả 403 (không phải 401),
    # trước đây bot không đăng nhập lại nên kẹt lỗi 403 mãi.
    if resp.status_code in (401, 403):
        return None, "expired_token"

    resp.raise_for_status()
    appointments = resp.json()
    if not isinstance(appointments, list):
        return [], None

    # Lọc theo khoảng ngày mong muốn (so sánh chuỗi YYYY-MM-DD là đúng thứ tự)
    # và bỏ slot đã qua giờ - API vẫn trả về slot của hôm nay dù giờ đã trôi qua.
    current = vancouver_now()
    filtered = [
        a for a in appointments
        if SEARCH_FROM <= slot_date(a) <= SEARCH_TO and slot_is_future(a, current)
    ]

    # API không đảm bảo đã sắp xếp -> tự sắp theo (ngày, giờ)
    filtered.sort(key=lambda a: (slot_date(a), slot_time(a)))

    return filtered, None

def send_telegram(message):
    """Gửi thông báo qua Telegram."""
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        print(f"[{now()}] Đã gửi Telegram thành công")
    except Exception as e:
        print(f"[{now()}] Lỗi gửi Telegram: {e}")

def build_alert(location_name, new_slots, appointments):
    """Soạn tin nhắn: liệt kê TOÀN BỘ slot đang trống trong lần quét này,
    slot mới xuất hiện được đánh dấu 🆕, khỏi phải dò lại tin nhắn cũ."""
    new_keys = {(slot_date(a), slot_time(a)) for a in new_slots}
    lines = [
        f"🎉 <b>{location_name}</b>\n"
        f"<b>{len(new_slots)} slot mới</b> · tổng <b>{len(appointments)}</b> slot đang trống:",
        "",
    ]
    for appt in appointments[:MAX_SLOTS_SHOWN]:
        mark = "🆕" if (slot_date(appt), slot_time(appt)) in new_keys else "📅"
        lines.append(f"{mark} {slot_date(appt)} lúc {slot_time(appt)}")
    if len(appointments) > MAX_SLOTS_SHOWN:
        lines.append(f"... và {len(appointments) - MAX_SLOTS_SHOWN} slot nữa")
    lines += [
        "",
        f"Khoảng tìm: {SEARCH_FROM} → {SEARCH_TO}",
        "",
        f"👉 Đặt ngay: {BOOKING_URL}",
    ]
    return "\n".join(lines)

def now():
    return vancouver_now().strftime("%H:%M:%S")

# ============================================================
# VÒNG LẶP CHÍNH
# ============================================================
def main():
    # Lọc địa điểm theo ICBC_LOCATION nếu có
    if ICBC_LOCATION:
        matched = {k: v for k, v in LOCATIONS.items() if ICBC_LOCATION.lower() in k.lower()}
        if not matched:
            raise ValueError(
                f"Không tìm thấy địa điểm '{ICBC_LOCATION}'. "
                f"Các địa điểm hợp lệ: {', '.join(LOCATIONS.keys())}"
            )
        active_locations = matched
    else:
        active_locations = LOCATIONS

    if SEARCH_FROM > SEARCH_TO:
        raise ValueError(f"SEARCH_FROM ({SEARCH_FROM}) phải <= SEARCH_TO ({SEARCH_TO})")

    print("=" * 50)
    print("🚗 ICBC Road Test Slot Bot")
    print(f"Loại thi: {EXAM_TYPE}")
    print(f"Kiểm tra mỗi {CHECK_INTERVAL} giây")
    print(f"Tìm lịch từ {SEARCH_FROM} đến {SEARCH_TO}")
    print(f"Địa điểm: {', '.join(active_locations.keys())}")
    print("=" * 50)

    send_telegram(
        f"🤖 <b>Bot ICBC đã khởi động!</b>\n"
        f"Đang tìm lịch {EXAM_TYPE} từ {SEARCH_FROM} → {SEARCH_TO}\n"
        f"Check mỗi {CHECK_INTERVAL}s tại: {', '.join(active_locations.keys())}"
    )

    token = None
    seen = {}                 # location_name -> set các slot key đã thông báo
    last_heartbeat = time.time()

    # Chống chết ngầm: nếu lỗi lặp lại liên tục thì báo về Telegram
    # (tối đa 1 tin/giờ để không spam), và báo lại khi bot hồi phục.
    consecutive_errors = 0
    last_error_notify = 0.0
    ERROR_NOTIFY_AFTER = 3          # báo sau 3 lần lỗi liên tiếp
    ERROR_NOTIFY_INTERVAL = 3600    # nhắc lại mỗi 1 giờ nếu vẫn lỗi
    location_errors = {}            # location_name -> số lần lỗi liên tiếp

    while True:
        try:
            if token is None:
                token = login()

            if consecutive_errors >= ERROR_NOTIFY_AFTER:
                send_telegram("✅ Bot đã hoạt động trở lại sau sự cố.")
            consecutive_errors = 0

            for location_name, pos_id in active_locations.items():
                try:
                    appointments, error = get_appointments(token, pos_id)

                    if error == "expired_token":
                        print(f"[{now()}] Token hết hạn, đăng nhập lại...")
                        token = login()
                        appointments, error = get_appointments(token, pos_id)

                    if appointments is None:
                        continue

                    current_keys = {slot_key(pos_id, a) for a in appointments}
                    previous_keys = seen.get(location_name, set())
                    # Slot mới = có bây giờ nhưng vòng trước chưa thấy.
                    # Gán lại current_keys cũng tự dọn slot đã biến mất, nên nếu
                    # slot đó quay lại sau này thì vẫn được báo tiếp.
                    new_slots = [a for a in appointments if slot_key(pos_id, a) not in previous_keys]
                    seen[location_name] = current_keys

                    if new_slots:
                        send_telegram(build_alert(location_name, new_slots, appointments))
                        earliest = new_slots[0]
                        print(f"[{now()}] {location_name}: {len(new_slots)} slot mới, "
                              f"sớm nhất {slot_date(earliest)} {slot_time(earliest)}")
                    elif appointments:
                        print(f"[{now()}] {location_name}: {len(appointments)} slot, không có gì mới")
                    else:
                        print(f"[{now()}] {location_name}: không có lịch")

                    time.sleep(2)  # Nhỏ delay giữa mỗi location

                except Exception as e:
                    print(f"[{now()}] Lỗi tại {location_name}: {e}")
                    location_errors[location_name] = location_errors.get(location_name, 0) + 1
                    # Địa điểm lỗi liên tục nhiều vòng -> báo Telegram (1 tin/giờ)
                    if (location_errors[location_name] >= ERROR_NOTIFY_AFTER
                            and time.time() - last_error_notify >= ERROR_NOTIFY_INTERVAL):
                        send_telegram(
                            f"⚠️ <b>Bot đang gặp lỗi khi check {location_name}</b>\n"
                            f"Lỗi lần {location_errors[location_name]} liên tiếp: <code>{e}</code>\n"
                            f"Bot vẫn tự thử lại, xem log trên Railway để biết chi tiết."
                        )
                        last_error_notify = time.time()
                else:
                    location_errors[location_name] = 0

            if HEARTBEAT_HOURS > 0 and time.time() - last_heartbeat >= HEARTBEAT_HOURS * 3600:
                total = sum(len(v) for v in seen.values())
                send_telegram(
                    f"💓 Bot vẫn đang chạy. Hiện theo dõi {total} slot "
                    f"trong khoảng {SEARCH_FROM} → {SEARCH_TO}."
                )
                last_heartbeat = time.time()

            print(f"[{now()}] Hoàn thành 1 vòng check. Chờ {CHECK_INTERVAL}s...")
            time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            print("\nBot dừng lại.")
            send_telegram("🛑 Bot ICBC đã dừng.")
            break
        except Exception as e:
            consecutive_errors += 1
            print(f"[{now()}] Lỗi nghiêm trọng (lần {consecutive_errors} liên tiếp): {e}")
            print("Thử lại sau 30 giây...")
            # Trước đây bot chết ngầm ở đây: lỗi lặp vô hạn mà không báo ai.
            if (consecutive_errors >= ERROR_NOTIFY_AFTER
                    and time.time() - last_error_notify >= ERROR_NOTIFY_INTERVAL):
                send_telegram(
                    f"🚨 <b>Bot đang lỗi, chưa check được lịch!</b>\n"
                    f"Lỗi lần {consecutive_errors} liên tiếp: <code>{e}</code>\n"
                    f"Thường do sai thông tin đăng nhập ICBC hoặc ICBC chặn/đổi API.\n"
                    f"Bot vẫn tự thử lại mỗi 30s. Xem log trên Railway để biết chi tiết."
                )
                last_error_notify = time.time()
            token = None
            time.sleep(30)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        # Crash trước cả vòng lặp chính (vd: cấu hình sai) -> cố báo về
        # Telegram trước khi chết, không thì bot chết ngầm không ai biết.
        print(f"[{now()}] CRASH: {e}")
        send_telegram(
            f"💥 <b>Bot crash ngay khi khởi động!</b>\n"
            f"<code>{e}</code>\n"
            f"Sửa cấu hình trong Railway Variables rồi redeploy.\n"
            f"(Hay gặp nhất: SEARCH_TO đã qua ngày hôm nay, hoặc sai tên ICBC_LOCATION)"
        )
        raise
