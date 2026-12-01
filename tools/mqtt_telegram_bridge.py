"""Puente MQTT -> Telegram (notify_mode = bridge).

Implementa el flujo de la Figura 4.1: nodo -> broker Mosquitto -> API de Telegram.
Se ejecuta junto al broker. Con notify_mode=bridge el nodo solo publica por MQTT.
"""
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapters.mqtt_out import create_mqtt_client                       # noqa: E402
from adapters.telegram_out import (TelegramCallbackListener, TelegramNotifier,  # noqa: E402
                                   caregiver_keyboard)
from core.config import Settings                                       # noqa: E402
from core.logging_setup import setup_logging                           # noqa: E402
from core.payload import build_fall_payload, format_telegram_message   # noqa: E402

log = logging.getLogger("bridge")


def main():
    settings = Settings.load()
    setup_logging(settings.get("logging", "level", "INFO"), "logs/bridge.log")
    token, chat_id = settings.telegram_credentials()
    if not (token and chat_id):
        sys.exit("Faltan credenciales de Telegram")
    notifier = TelegramNotifier(token, chat_id)
    topic = settings.get("mqtt", "topic", "fall_detection/edge")

    client = create_mqtt_client(settings.get("mqtt", "client_id", "fall_detector_01") + "_bridge")
    user = settings.get("mqtt", "username", "")
    if user:
        client.username_pw_set(user, settings.get("mqtt", "password", "") or None)
    if settings.get("mqtt", "use_tls", False):
        client.tls_set(ca_certs=settings.get("mqtt", "ca_certs", "") or None)

    def on_response(action, event_id, who):
        status = "EN_CAMINO" if action == "ack" else "FALSA_ALARMA"
        client.publish(topic, build_fall_payload(
            settings.get("app", "device_id", "nodo-hab-01"), "CAREGIVER_RESPONSE", status, 0.0,
            event_id=event_id, extra={"responder": who}), qos=1)

    def on_connect(c, userdata, flags, rc, *args):
        c.subscribe(topic, qos=1)
        log.info("Puente conectado y suscrito a %s", topic)

    def on_message(c, userdata, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except ValueError:
            return
        text = format_telegram_message(data)
        if text is None:
            return
        markup = caregiver_keyboard(data.get("event_id", "na")) \
            if data.get("event_type") == "FALL_DETECTED" else None
        for attempt in range(5):                       # reintentos con backoff
            if notifier.send_alert(text, markup):
                return
            time.sleep(min(2 ** attempt, 30))
        log.error("No se pudo reenviar %s a Telegram", data.get("event_type"))

    client.on_connect, client.on_message = on_connect, on_message
    TelegramCallbackListener(notifier, chat_id, on_response).start()
    client.connect(settings.get("mqtt", "broker", "localhost"), settings.get("mqtt", "port", 1883), 30)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
