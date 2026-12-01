"""Despacho asíncrono con reintentos y cola de pendientes (RNF-09, RNF-05, RF-09).

Corre en un hilo aparte para no bloquear el lazo de video. Cada canal (MQTT, Telegram)
se reintenta de forma independiente con backoff exponencial y respetando el orden de
los eventos. Mide la latencia de la ec. 4.1: T_total = t_proc_local + t_mqtt + t_api_telegram.
"""
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field

log = logging.getLogger(__name__)
CHANNELS = ("mqtt", "telegram")


@dataclass
class AlertEvent:
    event_type: str
    payload_json: str | None          # None => no se publica por MQTT
    text: str | None                  # None => no se envía a Telegram
    reply_markup: dict | None = None
    t_confirmed: float = field(default_factory=time.monotonic)
    t_submitted: float = 0.0
    done: dict = field(default_factory=lambda: {"mqtt": False, "telegram": False})
    next_try: dict = field(default_factory=lambda: {"mqtt": 0.0, "telegram": 0.0})
    attempts: dict = field(default_factory=lambda: {"mqtt": 0, "telegram": 0})
    duration: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.payload_json is None:
            self.done["mqtt"] = True
        if self.text is None:
            self.done["telegram"] = True


class AlertDispatcher(threading.Thread):
    def __init__(self, mqtt_pub=None, notifier=None, max_pending=100, backoff_max=30.0,
                 latency_target_s=3.0):
        super().__init__(name="alert-dispatcher", daemon=True)
        self.mqtt, self.notifier = mqtt_pub, notifier
        self.max_pending, self.backoff_max = max_pending, backoff_max
        self.latency_target_s = latency_target_s
        self._pending = deque()
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop_evt = threading.Event()

    def submit(self, ev: AlertEvent):
        ev.t_submitted = time.monotonic()
        if self.mqtt is None:
            ev.done["mqtt"] = True
        if self.notifier is None:
            ev.done["telegram"] = True
        with self._lock:
            if len(self._pending) >= self.max_pending:
                dropped = self._pending.popleft()
                log.error("Cola de alertas llena: se descarta %s", dropped.event_type)
            self._pending.append(ev)
        log.info("Alerta encolada: %s", ev.event_type)
        self._wake.set()

    def pending_count(self):
        with self._lock:
            return len(self._pending)

    def stop(self, flush_timeout=5.0):
        deadline = time.monotonic() + flush_timeout
        while self.pending_count() and time.monotonic() < deadline:
            time.sleep(0.1)
        if self.pending_count():
            log.warning("Se cierra con %d alertas sin entregar", self.pending_count())
        self._stop_evt.set()
        self._wake.set()

    def run(self):
        while not self._stop_evt.is_set():
            self._wake.wait(0.25)
            self._wake.clear()
            for ch in CHANNELS:
                self._service(ch)
            with self._lock:
                while self._pending and all(self._pending[0].done.values()):
                    self._pending.popleft()

    def _service(self, ch):
        with self._lock:
            events = list(self._pending)
        for ev in events:                       # respeta el orden por canal
            if ev.done[ch]:
                continue
            if time.monotonic() < ev.next_try[ch]:
                return
            t0 = time.monotonic()
            try:
                ok = (self.mqtt.publish_json(ev.payload_json, qos=1) if ch == "mqtt"
                      else self.notifier.send_alert(ev.text, ev.reply_markup))
            except Exception as exc:
                log.warning("Error inesperado en canal %s: %s", ch, exc)
                ok = False
            dur = time.monotonic() - t0
            if ok:
                ev.done[ch] = True
                ev.duration[ch] = dur
                self._log_delivery(ch, ev, dur)
                self._wake.set()
            else:
                ev.attempts[ch] += 1
                delay = min(2.0 ** ev.attempts[ch], self.backoff_max)
                ev.next_try[ch] = time.monotonic() + delay
                log.warning("Canal %s: intento %d fallido para %s; reintento en %.0fs",
                            ch, ev.attempts[ch], ev.event_type, delay)
            return

    def _log_delivery(self, ch, ev, dur):
        e2e = time.monotonic() - ev.t_confirmed
        log.info("Entregado por %s: %s | e2e=%.2fs (t_proc=%.3fs, t_mqtt=%s, t_%s=%.2fs)",
                 ch, ev.event_type, e2e, ev.t_submitted - ev.t_confirmed,
                 f"{ev.duration['mqtt']:.2f}s" if "mqtt" in ev.duration else "n/a", ch, dur)
        if ch == "telegram" and ev.attempts["telegram"] == 0 and e2e > self.latency_target_s:
            log.warning("Latencia e2e %.2fs supera el objetivo de %.1fs (RNF-05)", e2e,
                        self.latency_target_s)
