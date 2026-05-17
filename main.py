import requests
import time
import os
import json
from datetime import datetime

# ============================================================
# CẤU HÌNH - Điền thông tin của bạn vào đây
# ============================================================
LAST_NAME       = os.getenv("ICBC_LAST_NAME", "NGUYEN")
LICENSE_NUMBER  = os.getenv("ICBC_LICENSE", "1234567")
KEYWORD         = os.getenv("ICBC_KEYWORD", "your_keyword")
ICBC_LOCATION   = os.getenv("ICBC_LOCATION", "")  # Tên địa điểm đã đăng ký, để trống = check tất cả

# Khoảng thời gian muốn tìm lịch (YYYY-MM-DD)
SEARCH_FROM     = os.getenv("SEARCH_FROM", "2025-05-18")
SEARCH_TO       = os.getenv("SEARCH_TO",   "2025-09-30")

# Telegram
TELEGRAM_TOKEN  = os.getenv("TELEGRAM_TOKEN", "123456:ABC-your-bot-token")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "your_chat_id")

# Check mỗi bao nhiêu giây (60s là ổn, đừng để quá ngắn sẽ bị block)
CHECK_INTERVAL  = int(os.getenv("CHECK_INTERVAL", "60"))

# ============================================================
# DANH SÁCH ĐỊA ĐIỂM THI - Vancouver area
# ============================================================
# Tìm thêm location ID: mở DevTools khi dùng ICBC website,
# xem network request đến /appointment/availableappointments
LOCATIONS = {
    "Point Grey (Vancouver)"    : 9,
    "Vancouver (Kingsway)"      : 275,
    "Burnaby (Cariboo)"         : 8,
    "New Westminster"           : 93,
    "Surrey"                    : 11,
    "Richmond"                  : 271,
    "North Vancouver"           : 269,
    "Coquitlam"                 : 270,
}

# ============================================================
# API ICBC
# ============================================================
BASE_URL = "https://onlinebusiness.icbc.com/deas-api/v1"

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
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    }
    resp = requests.put(url, json=payload, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    token = data.get("auth")
    if not token:
        raise ValueError(f"Đăng nhập thất bại: {data}")
    print(f"[{now()}] Đăng nhập thành công")
    return token

def get_appointments(token, pos_id, location_name):
    """Lấy danh sách lịch trống tại một địa điểm."""
    url = f"{BASE_URL}/appointment/availableAppointments"
    headers = {
        "Content-Type": "application/json",
        "Authorization": token,
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    }
    payload = {
        "aPosID": pos_id,
        "examType": "5-R-1",          # Class 5 Road Test
        "examDate": SEARCH_FROM,
        "ignoreReserveTime": "false",
        "prfDaysOfWeek": "[0,1,2,3,4,5,6]",  # Tất cả các ngày trong tuần
        "prfPartsOfDay": "[0,1]",             # Sáng và chiều
        "lastName": LAST_NAME,
        "licenseNumber": LICENSE_NUMBER,
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=15)

    if resp.status_code == 401:
        return None, "expired_token"

    resp.raise_for_status()
    appointments = resp.json()

    # Lọc theo khoảng ngày mong muốn
    filtered = []
    for appt in appointments:
        appt_date = appt.get("appointmentDt", {}).get("date", "")
        if SEARCH_FROM <= appt_date <= SEARCH_TO:
            filtered.append(appt)

    return filtered, None

def send_telegram(message):
    """Gửi thông báo qua Telegram."""
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        print(f"[{now()}] Đã gửi Telegram thành công")
    except Exception as e:
        print(f"[{now()}] Lỗi gửi Telegram: {e}")

def format_appointment(appt, location_name):
    """Format thông tin lịch thi để hiển thị."""
    dt = appt.get("appointmentDt", {})
    date = dt.get("date", "N/A")
    time_str = dt.get("time", "N/A")
    # Chuyển từ "08:00:00" → "08:00"
    if len(time_str) > 5:
        time_str = time_str[:5]
    return f"📍 {location_name}\n📅 {date} lúc {time_str}"

def now():
    return datetime.now().strftime("%H:%M:%S")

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

    print("=" * 50)
    print("🚗 ICBC Road Test Slot Bot")
    print(f"Kiểm tra mỗi {CHECK_INTERVAL} giây")
    print(f"Tìm lịch từ {SEARCH_FROM} đến {SEARCH_TO}")
    print(f"Địa điểm: {', '.join(active_locations.keys())}")
    print("=" * 50)

    # Gửi thông báo start
    send_telegram(
        f"🤖 <b>Bot ICBC đã khởi động!</b>\n"
        f"Đang tìm lịch Class 5 từ {SEARCH_FROM} → {SEARCH_TO}\n"
        f"Check mỗi {CHECK_INTERVAL}s tại: {', '.join(active_locations.keys())}"
    )

    token = None
    last_found = {}  # Lưu slot đã thông báo để tránh spam

    while True:
        try:
            # Login hoặc refresh token
            if token is None:
                token = login()

            found_any = False

            for location_name, pos_id in active_locations.items():
                try:
                    appointments, error = get_appointments(token, pos_id, location_name)

                    if error == "expired_token":
                        print(f"[{now()}] Token hết hạn, đăng nhập lại...")
                        token = login()
                        appointments, error = get_appointments(token, pos_id, location_name)

                    if appointments:
                        # Lấy slot sớm nhất
                        earliest = appointments[0]
                        slot_key = f"{pos_id}_{earliest.get('appointmentDt', {}).get('date')}"

                        # Chỉ thông báo nếu slot này chưa thông báo trước đó
                        if slot_key not in last_found:
                            found_any = True
                            last_found[slot_key] = True

                            msg = (
                                f"🎉 <b>Có lịch thi mới!</b>\n\n"
                                f"{format_appointment(earliest, location_name)}\n\n"
                                f"Còn <b>{len(appointments)}</b> slot tại địa điểm này\n\n"
                                f"👉 Đặt ngay: https://onlinebusiness.icbc.com/webdeas-ui/home"
                            )
                            send_telegram(msg)
                            print(f"[{now()}] Tìm thấy slot tại {location_name}!")
                        else:
                            print(f"[{now()}] {location_name}: slot cũ, bỏ qua")
                    else:
                        print(f"[{now()}] {location_name}: không có lịch")
                        # Xóa key cũ nếu slot đã biến mất
                        keys_to_remove = [k for k in last_found if k.startswith(f"{pos_id}_")]
                        for k in keys_to_remove:
                            del last_found[k]

                    time.sleep(2)  # Nhỏ delay giữa mỗi location

                except requests.HTTPError as e:
                    print(f"[{now()}] Lỗi HTTP tại {location_name}: {e}")
                except Exception as e:
                    print(f"[{now()}] Lỗi tại {location_name}: {e}")

            print(f"[{now()}] Hoàn thành 1 vòng check. Chờ {CHECK_INTERVAL}s...")
            time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            print("\nBot dừng lại.")
            send_telegram("🛑 Bot ICBC đã dừng.")
            break
        except Exception as e:
            print(f"[{now()}] Lỗi nghiêm trọng: {e}")
            print(f"Thử lại sau 30 giây...")
            token = None
            time.sleep(30)

if __name__ == "__main__":
    main()
