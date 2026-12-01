"""Telegram Bot API (HTTPS/TLS): alertas con botones interactivos (RF-09, RF-10, RNF-12)."""
import logging
import threading

import requests

log = logging.getLogger(__name__)

ACTION_LABELS = {"ack": "Asistencia en camino", "cancel": "Falsa alarma"}


def caregiver_keyboard(event_id: str) -> dict:
    return {"inline_keyboard": [[
        {"text": "🚑 Asistencia en camino", "callback_data": f"ack|{event_id}"},
        {"text": "❌ Falsa alarma", "callback_data": f"cancel|{event_id}"},
    ]]}


class TelegramNotifier:
    def __init__(self, bot_token, chat_id, timeout=3.0):
        self.bot_token = bot_token
        self.chat_id = str(chat_id)
        self.timeout = timeout
        self._base = f"https://api.telegram.org/bot{bot_token}"

    def _safe(self, exc) -> str:
        """Evita filtrar el token en la bitácora (las excepciones de requests incluyen la URL)."""
        return str(exc).replace(self.bot_token, "***")

    def _call(self, method, payload, timeout=None):
        resp = requests.post(f"{self._base}/{method}", json=payload,
                             timeout=timeout or self.timeout)
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        return resp.json()

    def send_alert(self, text, reply_markup=None) -> bool:
        payload = {"chat_id": self.chat_id, "text": text, "parse_mode": "HTML"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        try:
            self._call("sendMessage", payload)
            return True
        except Exception as exc:
            log.warning("Fallo al enviar a Telegram: %s", self._safe(exc))
            return False

    def get_updates(self, offset=None, poll_timeout=20):
        payload = {"timeout": poll_timeout, "allowed_updates": ["callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        try:
            return self._call("getUpdates", payload, timeout=poll_timeout + 10).get("result", [])
        except Exception as exc:
            raise RuntimeError(self._safe(exc)) from None

    def answer_callback(self, callback_id, text):
        try:
            self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})
        except Exception as exc:
            log.debug("answerCallbackQuery: %s", self._safe(exc))

    def clear_buttons(self, message):
        try:
            self._call("editMessageReplyMarkup", {
                "chat_id": message["chat"]["id"], "message_id": message["message_id"],
                "reply_markup": {"inline_keyboard": []}})
        except Exception as exc:
            log.debug("editMessageReplyMarkup: %s", self._safe(exc))


class TelegramCallbackListener(threading.Thread):
    """Long-polling de los botones. Solo acepta respuestas del chat autorizado."""

    def __init__(self, notifier: TelegramNotifier, allowed_chat_id, on_response):
        super().__init__(name="telegram-callbacks", daemon=True)
        self.notifier = notifier
        self.allowed_chat_id = str(allowed_chat_id)
        self.on_response = on_response          # callable(action, event_id, who)
        self._stop_evt = threading.Event()

    def stop(self):
        self._stop_evt.set()

    def run(self):
        offset, backoff = None, 2
        while not self._stop_evt.is_set():
            try:
                for upd in self.notifier.get_updates(offset):
                    offset = upd["update_id"] + 1
                    self._handle(upd)
                backoff = 2
            except Exception as exc:
                log.debug("getUpdates falló (%s); reintento en %ss", exc, backoff)
                self._stop_evt.wait(backoff)
                backoff = min(backoff * 2, 60)

    def _handle(self, upd):
        cq = upd.get("callback_query")
        if not cq:
            return
        message = cq.get("message") or {}
        if str((message.get("chat") or {}).get("id")) != self.allowed_chat_id:
            log.warning("Callback ignorado: chat no autorizado")
            return
        try:
            action, event_id = cq["data"].split("|", 1)
        except (KeyError, ValueError):
            return
        if action not in ACTION_LABELS:
            return
        who = (cq.get("from") or {}).get("first_name") or (cq.get("from") or {}).get("username") or "?"
        self.notifier.answer_callback(cq["id"], "Respuesta registrada")
        self.notifier.clear_buttons(message)
        self.notifier.send_alert(f"📝 <b>{ACTION_LABELS[action]}</b> — registrado por {who}.")
        self.on_response(action, event_id, who)
