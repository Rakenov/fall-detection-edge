# adapters/telegram_out.py
import requests

class TelegramNotifier:
    def __init__(self, bot_token, chat_id):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.api_url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"

    def send_alert(self, message):
        """Despacha el mensaje de alerta vía HTTP POST a Telegram"""
        payload = {
            "chat_id": self.chat_id,
            "text": message,
            "parse_mode": "Markdown"
        }
        try:
            # Timeout corto para no bloquear el flujo de video si no hay internet
            response = requests.post(self.api_url, json=payload, timeout=3.0)
            if response.status_code == 200:
                print("[TELEMETRÍA] Alerta enviada a Telegram con éxito.")
                return True
            else:
                print(f"[ERROR] Fallo al enviar Telegram: {response.text}")
                return False
        except Exception as e:
            print(f"[ERROR] Excepción de red en Telegram: {e}")
            return False