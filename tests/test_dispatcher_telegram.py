import time

from adapters.alert_dispatcher import AlertDispatcher, AlertEvent
from adapters.telegram_out import TelegramCallbackListener, TelegramNotifier, caregiver_keyboard
from core.config import Settings


class FlakyMqtt:
    def __init__(self, fail_times):
        self.fail_times, self.sent = fail_times, []

    def publish_json(self, payload, qos=1):
        if self.fail_times > 0:
            self.fail_times -= 1
            return False
        self.sent.append(payload)
        return True


class FakeNotifier:
    def __init__(self, fail_times=0):
        self.fail_times, self.sent = fail_times, []

    def send_alert(self, text, reply_markup=None):
        if self.fail_times > 0:
            self.fail_times -= 1
            return False
        self.sent.append((text, reply_markup))
        return True

    def answer_callback(self, *a): pass
    def clear_buttons(self, *a): pass


def wait_until(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_offline_alerts_are_retried_and_delivered_in_order():
    mqtt, tg = FlakyMqtt(fail_times=3), FakeNotifier(fail_times=2)
    d = AlertDispatcher(mqtt, tg, backoff_max=0.05)
    d.start()
    d.submit(AlertEvent("FALL_DETECTED", '{"n":1}', "alerta 1", caregiver_keyboard("e1")))
    d.submit(AlertEvent("FALL_RESOLVED", '{"n":2}', "alerta 2"))
    assert wait_until(lambda: d.pending_count() == 0)
    d.stop(1.0)
    assert mqtt.sent == ['{"n":1}', '{"n":2}']
    assert [m[0] for m in tg.sent] == ["alerta 1", "alerta 2"]
    assert tg.sent[0][1] is not None


def test_event_without_text_skips_telegram():
    mqtt, tg = FlakyMqtt(0), FakeNotifier()
    d = AlertDispatcher(mqtt, tg)
    d.start()
    d.submit(AlertEvent("CAREGIVER_RESPONSE", '{"x":1}', None))
    assert wait_until(lambda: d.pending_count() == 0)
    d.stop(1.0)
    assert mqtt.sent == ['{"x":1}'] and tg.sent == []


def test_listener_accepts_only_authorized_chat():
    calls = []
    lst = TelegramCallbackListener(FakeNotifier(), "111", lambda a, e, w: calls.append((a, e, w)))
    ok = {"callback_query": {"id": "1", "data": "ack|ab12", "from": {"first_name": "Ana"},
                             "message": {"chat": {"id": 111}, "message_id": 5}}}
    bad = {"callback_query": {"id": "2", "data": "cancel|ab12", "from": {"first_name": "X"},
                              "message": {"chat": {"id": 999}, "message_id": 6}}}
    lst._handle(ok)
    lst._handle(bad)
    assert calls == [("ack", "ab12", "Ana")]


def test_token_is_masked_in_error_messages():
    n = TelegramNotifier("123:SECRET", "1")
    assert "SECRET" not in n._safe(Exception("url /bot123:SECRET/sendMessage failed"))


def test_settings_typing_defaults_and_placeholder():
    import os
    os.environ.pop('TELEGRAM_BOT_TOKEN', None); os.environ.pop('TELEGRAM_CHAT_ID', None)
    s = Settings.from_dict({"fsm": {"vy_threshold": "0.7", "recovery_frames": "4"},
                            "app": {"headless": "true"},
                            "TELEGRAM": {"bot_token": "REEMPLAZAR_X", "chat_id": "1"}})
    assert s.get("fsm", "vy_threshold", 0.5) == 0.7
    assert s.get("fsm", "recovery_frames", 5) == 4
    assert s.get("app", "headless", False) is True
    assert s.get("fsm", "missing", 9.0) == 9.0
    assert s.telegram_credentials() == ("", "")
