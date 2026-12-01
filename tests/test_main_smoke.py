"""Prueba de humo de main.run_pipeline con cámara y MQTT simulados (sin mediapipe ni broker)."""
import json
import sys
import types

import numpy as np
from helpers import LIE, STAND, blend, make_landmarks

from core.config import Settings

FPS = 15


def test_main_emits_alarm_then_resolved_over_mqtt():
    import os
    os.environ.pop('TELEGRAM_BOT_TOKEN', None); os.environ.pop('TELEGRAM_CHAT_ID', None)
    seq = [make_landmarks(STAND)] * 10
    seq += [make_landmarks(blend(STAND, LIE, k / 5)) for k in range(1, 6)]
    seq += [make_landmarks(LIE)] * (FPS * 7)
    seq += [make_landmarks(STAND)] * (FPS * 2)

    published = []

    class FakeCamera:
        def __init__(self, **kw): self.i = 0
        def read(self):
            if self.i >= len(seq):
                return types.SimpleNamespace(ok=False, landmarks=None, frame=None, timestamp_s=0)
            lm, t = seq[self.i], self.i / FPS
            self.i += 1
            return types.SimpleNamespace(ok=True, landmarks=lm, timestamp_s=t,
                                         frame=np.zeros((480, 640, 3), np.uint8))
        def release(self): pass

    class FakeMqtt:
        def __init__(self, **kw): pass
        def start(self): pass
        def stop(self): pass
        def publish_json(self, payload, qos=1):
            published.append(json.loads(payload))
            return True

    fake_cam = types.ModuleType("adapters.camera_in"); fake_cam.CameraInputAdapter = FakeCamera
    fake_mqtt = types.ModuleType("adapters.mqtt_out"); fake_mqtt.MqttPublisher = FakeMqtt
    saved = {k: sys.modules.get(k) for k in ("adapters.camera_in", "adapters.mqtt_out", "main")}
    sys.modules["adapters.camera_in"], sys.modules["adapters.mqtt_out"] = fake_cam, fake_mqtt
    sys.modules.pop("main", None)
    try:
        import main
        main.run_pipeline("fake.mp4", Settings.from_dict({"app": {"location": "Sala"}}),
                          headless=True)
    finally:
        for k, v in saved.items():
            if v is None: sys.modules.pop(k, None)
            else: sys.modules[k] = v

    kinds = [p["event_type"] for p in published]
    assert kinds == ["FALL_DETECTED", "FALL_RESOLVED"], kinds
    assert published[0]["status"] == "CRITICAL" and published[0]["location"] == "Sala"
    assert 4.9 <= published[0]["fsm_immobility_time_sec"] <= 5.5
