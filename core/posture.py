"""Identificación de posturas y movimientos (RF-04): de pie, caminando, sentado, cayendo, tendido."""
from dataclasses import dataclass
from enum import Enum

from .fsm_fall import SystemState


class Posture(Enum):
    DE_PIE = "DE_PIE"
    CAMINANDO = "CAMINANDO"
    SENTADO = "SENTADO"
    CAYENDO = "CAYENDO"
    TENDIDO = "TENDIDO"
    INDETERMINADO = "INDETERMINADO"


@dataclass
class PostureConfig:
    upright_max_deg: float = 30.0       # torso casi vertical
    lying_min_deg: float = 60.0
    aspect_lying: float = 1.0
    sitting_thigh_ratio: float = 0.5    # |Δy rodilla-cadera| / torso por debajo => sentado
    walking_speed_tl: float = 0.25      # torsos / s de desplazamiento horizontal de cadera


def classify_posture(pose, state: SystemState, cfg: PostureConfig | None = None) -> Posture:
    cfg = cfg or PostureConfig()
    if state in (SystemState.DESCENSO, SystemState.IMPACTO):
        return Posture.CAYENDO
    if pose is None:
        return Posture.INDETERMINADO
    if (pose.theta_deg >= cfg.lying_min_deg and pose.aspect_ratio is not None
            and pose.aspect_ratio > cfg.aspect_lying):
        return Posture.TENDIDO
    if pose.theta_deg <= cfg.upright_max_deg and pose.thigh_ratio is not None:
        if pose.thigh_ratio < cfg.sitting_thigh_ratio:
            return Posture.SENTADO
        if pose.hip_speed_tl > cfg.walking_speed_tl:
            return Posture.CAMINANDO
        return Posture.DE_PIE
    return Posture.INDETERMINADO
