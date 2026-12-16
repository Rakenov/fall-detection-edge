import os
import requests


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        raise SystemExit("Faltan las credenciales de Telegram.")

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    try:
        response = requests.post(
            url,
            data={
                "chat_id": chat_id,
                "text": "✅ Prueba de Telegram: sistema Edge AI conectado correctamente.",
            },
            timeout=15,
        )
        result = response.json()

        if result.get("ok"):
            print("ÉXITO: mensaje enviado correctamente.")
        else:
            print("ERROR:", result.get("description"))

    except requests.RequestException as error:
        print("Error de conexión:", error)


if __name__ == "__main__":
    main()