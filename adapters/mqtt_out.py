"""Cliente MQTT persistente (QoS 1) con reconexión automática (RNF-09) y TLS opcional (RNF-12)."""
import logging

import paho.mqtt.client as mqtt

log = logging.getLogger(__name__)


def create_mqtt_client(client_id: str):
    """Compatible con paho-mqtt 1.x y 2.x."""
    try:
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    except AttributeError:
        return mqtt.Client(client_id=client_id)


class MqttPublisher:
    def __init__(self, broker, port, topic, client_id="fall_detector_01",
                 username=None, password=None, use_tls=False, ca_certs=None, keepalive=30):
        self.broker, self.port, self.topic, self.keepalive = broker, int(port), topic, keepalive
        self.client = create_mqtt_client(client_id)
        if username:
            self.client.username_pw_set(username, password or None)
        if use_tls:
            self.client.tls_set(ca_certs=ca_certs or None)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    def start(self):
        """Conexión no bloqueante: si el broker no está disponible reintenta en segundo plano."""
        try:
            self.client.connect_async(self.broker, self.port, keepalive=self.keepalive)
            self.client.loop_start()
        except Exception as exc:
            log.error("No se pudo iniciar el cliente MQTT: %s", exc)

    def publish_json(self, json_payload: str, qos: int = 1, timeout: float = 3.0) -> bool:
        try:
            if not self.client.is_connected():
                return False
            info = self.client.publish(self.topic, payload=json_payload, qos=qos)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                return False
            info.wait_for_publish(timeout=timeout)
            return bool(info.is_published())
        except Exception as exc:
            log.warning("Fallo de publicación MQTT en %s:%s -> %s", self.broker, self.port, exc)
            return False

    def stop(self):
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass
