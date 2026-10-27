from enum import Enum


class FallState(str, Enum):
    BASAL = "basal"
    ALERT = "alerta"
    EMERGENCY = "emergencia"


class FallStateMachine:
    def __init__(
        self,
        alert_threshold=0.50,
        emergency_threshold=0.80,
        alert_timeout_seconds=5,
        emergency_timeout_seconds=10,
    ):
        self.state = FallState.BASAL
        self.alert_threshold = alert_threshold
        self.emergency_threshold = emergency_threshold
        self.alert_timeout_seconds = alert_timeout_seconds
        self.emergency_timeout_seconds = emergency_timeout_seconds

        self.entered_state_at = 0.0
        self.last_transition = 0.0

    def update(self, risk_score, now=None):
        import time

        now = time.time() if now is None else now

        if risk_score < self.alert_threshold:
            self.state = FallState.BASAL
            self.entered_state_at = now
            return self.state

        if risk_score >= self.emergency_threshold:
            self.state = FallState.EMERGENCY
            self.entered_state_at = now
            return self.state

        if risk_score >= self.alert_threshold:
            if self.state == FallState.BASAL:
                self.state = FallState.ALERT
                self.entered_state_at = now
            elif self.state == FallState.ALERT:
                if (now - self.entered_state_at) >= self.alert_timeout_seconds:
                    self.state = FallState.EMERGENCY
                    self.entered_state_at = now
            return self.state

        return self.state

    def to_dict(self):
        return {
            "state": self.state.value,
            "alert_threshold": self.alert_threshold,
            "emergency_threshold": self.emergency_threshold,
        }
