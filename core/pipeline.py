"""Pipeline de detección sin E/S: landmarks -> PoseFilter -> FSM -> postura.

Lo usan tanto main.py como tools/evaluate_dataset.py, de modo que lo evaluado
es exactamente lo que se ejecuta en producción.
"""
from dataclasses import dataclass

from .fsm_fall import FallStateMachine, Features, FsmConfig, FsmOutput
from .pose_filter import FilteredPose, PoseFilter
from .posture import Posture, PostureConfig, classify_posture


@dataclass
class PipelineResult:
    pose: FilteredPose | None
    features: Features | None
    fsm: FsmOutput
    posture: Posture


class DetectionPipeline:
    def __init__(self, pose_filter: PoseFilter, fsm: FallStateMachine,
                 posture_cfg: PostureConfig | None = None):
        self.pose_filter = pose_filter
        self.fsm = fsm
        self.posture_cfg = posture_cfg or PostureConfig()

    @classmethod
    def from_settings(cls, s):
        fsm_cfg = FsmConfig(
            vy_threshold=s.get("fsm", "vy_threshold", 0.5),
            descent_timeout_sec=s.get("fsm", "descent_timeout_sec", 2.0),
            impact_angle_deg=s.get("fsm", "impact_angle_deg", 60.0),
            recovery_angle_deg=s.get("fsm", "recovery_angle_deg", 45.0),
            aspect_threshold=s.get("fsm", "aspect_ratio_threshold", 1.0),
            immobility_window_sec=s.get("fsm", "immobility_window_sec", 5.0),
            recovery_frames=s.get("fsm", "recovery_frames", 5),
        )
        pose_filter = PoseFilter(
            visibility_threshold=s.get("pose", "visibility_threshold", 0.5),
            min_torso_length=s.get("pose", "min_torso_length", 0.08),
            max_gap_frames=s.get("pose", "max_occlusion_frames", 10),
            smoothing_alpha=s.get("pose", "smoothing_alpha", 0.6),
        )
        posture_cfg = PostureConfig(
            upright_max_deg=s.get("posture", "upright_max_deg", 30.0),
            lying_min_deg=fsm_cfg.impact_angle_deg,
            aspect_lying=fsm_cfg.aspect_threshold,
            sitting_thigh_ratio=s.get("posture", "sitting_thigh_ratio", 0.5),
            walking_speed_tl=s.get("posture", "walking_speed_tl", 0.25),
        )
        return cls(pose_filter, FallStateMachine(fsm_cfg), posture_cfg)

    def process(self, landmarks, width, height, t) -> PipelineResult:
        pose = self.pose_filter.update(landmarks, width, height, t)
        features = None
        if pose is not None:
            features = Features(pose.theta_deg, pose.vy_norm, pose.aspect_ratio)
        out = self.fsm.process(features, t)
        posture = classify_posture(pose, out.state, self.posture_cfg)
        return PipelineResult(pose, features, out, posture)
