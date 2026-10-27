import json

import paho.mqtt.client as mqtt


class MqttPublisher:
    def __init__(self, broker, port, topic, client_id, username=None, password=None):
        self.broker = broker
        self.port = port
        self.topic = topic
        self.client = mqtt.Client(client_id=client_id)
        if username:
            self.client.username_pw_set(username, password)

    def connect(self):
        self.client.connect(self.broker, self.port, 60)
        self.client.loop_start()

    def disconnect(self):
        self.client.loop_stop()
        self.client.disconnect()

    def publish_event(self, payload):
        self.client.publish(self.topic, json.dumps(payload), qos=1)
