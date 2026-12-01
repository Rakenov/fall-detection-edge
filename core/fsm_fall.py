"""FSM jerárquica de 5 estados del Capítulo II (ec. 2.7-2.10).

Q = {NORMAL, DESCENSO, IMPACTO, INMOVILIDAD, ALARMA}

  NORMAL      -> DESCENSO     si V_y > V_umbral                      (2.8)
  DESCENSO    -> IMPACTO      si θ_torso > 60° y R_aspecto > 1,0     (2.9)
  DESCENSO    -> NORMAL       si vence descent_timeout_sec (descenso controlado, p.ej. sentarse)
  IMPACTO     -> INMOVILIDAD  inicia el temporizador (e_inicio_timer) (2.10)
  INMOVILIDAD -> ALARMA       tras la ventana de 5 s sin incorporarse
  INMOVILIDAD -> NORMAL       si θ_torso < 45° durante N cuadros (cancela en silencio, HU-01)
  ALARMA      -> NORMAL       si θ_torso < 45° durante N cuadros (emite recuperación)

RN-3 (fail-safe): si la pose se pierde (features=None) en INMOVILIDAD, el temporizador
NO se reinicia: ante la duda se prioriza alertar.
"""
import logging
from dataclasses import dataclass
from enum import Enum

log = logging.getLogger(__name__)


class SystemState(Enum):
    NORMAL = "NORMAL"
    DESCENSO = "DESCENSO"
    IMPACTO = "IMPACTO"
    INMOVILIDAD = "INMOVILIDAD"
    ALARMA = "ALARMA"


@dataclass(frozen=True)
class Features:
    theta_deg: float | None
    vy_norm: float | None = None
    aspect_ratio: float | None = None


@dataclass
class FsmConfig:
    vy_threshold: float = 0.5          # alturas de cuadro / s
    descent_timeout_sec: float = 2.0
    impact_angle_deg: float = 60.0
    recovery_angle_deg: float = 45.0
    aspect_threshold: float = 1.0
    immobility_window_sec: float = 5.0
    recovery_frames: int = 5


@dataclass
class FsmOutput:
    state: SystemState
    alarm: bool = False        # se acaba de entrar a ALARMA (disparar alerta una vez)
    recovered: bool = False    # ALARMA -> NORMAL (notificar recuperación)
    cancelled: bool = False    # INMOVILIDAD -> NORMAL (cancelación silenciosa)
    immobility_sec: float = 0.0


class FallStateMachine:
    def __init__(self, config: FsmConfig | None = None):
        self.cfg = config or FsmConfig()
        self.reset()

    def reset(self):
        self.state = SystemState.NORMAL
        self.t_descent = None
        self.t_impact = None
        self.recovery_count = 0

    @property
    def immobility_threshold_sec(self):
        return self.cfg.immobility_window_sec

    def elapsed_immobility(self, t):
        return 0.0 if self.t_impact is None else max(0.0, t - self.t_impact)

    def _go(self, new_state, t, reason):
        log.info("FSM %s -> %s (%s) t=%.2fs", self.state.value, new_state.value, reason, t)
        self.state = new_state

    def _recovered(self, theta):
        if theta is not None and theta < self.cfg.recovery_angle_deg:
            self.recovery_count += 1
        else:
            self.recovery_count = 0
        return self.recovery_count >= self.cfg.recovery_frames

    def _clear(self):
        self.t_descent = None
        self.t_impact = None
        self.recovery_count = 0

    def process(self, features: Features | None, t: float) -> FsmOutput:
        cfg = self.cfg
        theta = features.theta_deg if features else None
        vy = features.vy_norm if features else None
        aspect = features.aspect_ratio if features else None
        elapsed = self.elapsed_immobility(t)
        out = FsmOutput(state=self.state)

        if self.state is SystemState.NORMAL:
            if vy is not None and vy > cfg.vy_threshold:
                self.t_descent = t
                self._go(SystemState.DESCENSO, t, f"Vy={vy:.2f} > {cfg.vy_threshold}")

        elif self.state is SystemState.DESCENSO:
            if (theta is not None and aspect is not None
                    and theta > cfg.impact_angle_deg and aspect > cfg.aspect_threshold):
                self.t_impact = t
                self.recovery_count = 0
                self._go(SystemState.IMPACTO, t, f"θ={theta:.0f}°, R={aspect:.2f}")
            elif t - self.t_descent > cfg.descent_timeout_sec:
                self._clear()
                self._go(SystemState.NORMAL, t, "descenso controlado (sin impacto)")

        elif self.state is SystemState.IMPACTO:
            self._go(SystemState.INMOVILIDAD, t, "inicio de temporizador")

        elif self.state is SystemState.INMOVILIDAD:
            if self._recovered(theta):
                out.cancelled = True
                out.immobility_sec = elapsed
                self._clear()
                self._go(SystemState.NORMAL, t, f"incorporado antes de {cfg.immobility_window_sec:.0f} s")
            elif self.recovery_count == 0 and elapsed >= cfg.immobility_window_sec:
                out.alarm = True
                self._go(SystemState.ALARMA, t, f"inmovilidad {elapsed:.1f} s")

        elif self.state is SystemState.ALARMA:
            if self._recovered(theta):
                out.recovered = True
                out.immobility_sec = elapsed
                self._clear()
                self._go(SystemState.NORMAL, t, "sujeto incorporado tras alarma")

        out.state = self.state
        if self.state in (SystemState.INMOVILIDAD, SystemState.ALARMA) and not out.recovered:
            out.immobility_sec = self.elapsed_immobility(t)
        return out
