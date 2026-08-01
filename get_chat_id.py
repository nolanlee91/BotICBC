"""Lấy TELEGRAM_CHAT_ID từ bot của bạn.

Cách dùng:
  1. Mở Telegram, tìm bot của bạn (t.me/Nolan_Icbc_bot), nhắn cho nó chữ "hi"
  2. Chạy: py -3 get_chat_id.py
  3. Script sẽ in ra chat ID và tự ghi vào .env

Chạy hoàn toàn trên máy bạn, token không đi đâu ngoài api.telegram.org.
"""
import os
import re
import sys

import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

def main():
    token = os.getenv("TELEGRAM_TOKEN", "").strip()
    if not token or token.startswith("123456"):
        sys.exit("Chưa có TELEGRAM_TOKEN trong .env")

    resp = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15)
    resp.raise_for_status()
    data = resp.json()

    if not data.get("ok"):
        sys.exit(f"Telegram báo lỗi: {data}")

    chats = {}
    for update in data.get("result", []):
        msg = update.get("message") or update.get("edited_message") or {}
        chat = msg.get("chat") or {}
        if chat.get("id"):
            name = chat.get("username") or chat.get("first_name") or chat.get("title") or "?"
            chats[chat["id"]] = name

    if not chats:
        sys.exit(
            "Chưa thấy tin nhắn nào.\n"
            "Mở Telegram -> tìm bot của bạn -> nhắn 'hi' -> chạy lại script này.\n"
            "(Telegram chỉ giữ update trong 24h, nhắn xong chạy luôn.)"
        )

    for chat_id, name in chats.items():
        print(f"  chat_id = {chat_id}   ({name})")

    chat_id = list(chats)[0]
    if len(chats) > 1:
        print(f"\nCó nhiều hơn 1 chat, dùng cái đầu tiên: {chat_id}")

    write_env(chat_id)
    print(f"\nĐã ghi TELEGRAM_CHAT_ID={chat_id} vào .env")

def write_env(chat_id):
    """Cập nhật dòng TELEGRAM_CHAT_ID trong .env, giữ nguyên phần còn lại."""
    if not os.path.exists(ENV_PATH):
        sys.exit(f"Không tìm thấy {ENV_PATH}")

    with open(ENV_PATH, encoding="utf-8") as f:
        content = f.read()

    line = f"TELEGRAM_CHAT_ID={chat_id}"
    if re.search(r"^TELEGRAM_CHAT_ID=.*$", content, flags=re.M):
        content = re.sub(r"^TELEGRAM_CHAT_ID=.*$", line, content, flags=re.M)
    else:
        content = content.rstrip("\n") + f"\n{line}\n"

    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write(content)

if __name__ == "__main__":
    main()
