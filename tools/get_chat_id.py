
import os
import requests

token = os.getenv("TELEGRAM_BOT_TOKEN")

if not token:
    raise SystemExit("Falta TELEGRAM_BOT_TOKEN")

url = f"https://api.telegram.org/bot{token}/getUpdates"

try:
    response = requests.get(url, timeout=15)
    data = response.json()

    if not data.get("ok"):
        raise SystemExit("Error de Telegram: " + data.get("description", "desconocido"))

    updates = data.get("result", [])

    if not updates:
        print("No hay mensajes. Envía /start al bot y vuelve a ejecutar.")
    else:
        for update in updates:
            message = update.get("message") or update.get("edited_message")

            if message:
                chat = message.get("chat", {})
                print("Chat ID:", chat.get("id"))
                print("Tipo:", chat.get("type"))
                print("---------------")

except requests.RequestException as error:
    print("Error de conexión:", error)
