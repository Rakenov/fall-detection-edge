import time
from enum import Enum

class SystemState(Enum):
    BASAL = "BASAL"
    VERIFICACION = "VERIFICACION"
    EMERGENCIA = "EMERGENCIA_DISPARADA"

class FallStateMachine:
    def __init__(self, immobility_threshold_sec=5.0, angle_fall_threshold=35.0, recovery_threshold=50.0):
        self.state = SystemState.BASAL
        self.immobility_threshold_sec = immobility_threshold_sec
        self.angle_fall_threshold = angle_fall_threshold
        self.recovery_threshold = recovery_threshold
        
        self.time_entered_floor = None
        self.recovery_counter = 0  # Contador de cuadros consecutivos de pie
        self.required_recovery_frames = 5

    def process_frame_data(self, spine_angle, current_time=None):
        if current_time is None:
            current_time = time.time()
        trigger_alarm = False

        if self.state == SystemState.BASAL:
            if spine_angle is not None and spine_angle <= self.angle_fall_threshold:
                self.state = SystemState.VERIFICACION
                self.time_entered_floor = current_time
                self.recovery_counter = 0
                print(f"[{time.strftime('%X')}] Colapso detectado (Ángulo: {spine_angle:.1f}°). Verificando inmovilidad...")

        elif self.state == SystemState.VERIFICACION:
            # Si el ángulo supera el umbral de recuperación
            if spine_angle is not None and spine_angle >= self.recovery_threshold:
                self.recovery_counter += 1
                if self.recovery_counter >= self.required_recovery_frames:
                    self.state = SystemState.BASAL
                    self.time_entered_floor = None
                    self.recovery_counter = 0
                    print(f"[{time.strftime('%X')}] Sujeto incorporado. Verificación cancelada.")
            else:
                self.recovery_counter = 0
                elapsed_floor_time = current_time - self.time_entered_floor
                
                if elapsed_floor_time >= self.immobility_threshold_sec:
                    self.state = SystemState.EMERGENCIA
                    trigger_alarm = True
                    print(f"[{time.strftime('%X')}] EMERGENCIA: Inmovilidad sostenida confirmada ({elapsed_floor_time:.1f}s).")

        elif self.state == SystemState.EMERGENCIA:
            if spine_angle is not None and spine_angle >= self.recovery_threshold:
                self.recovery_counter += 1
                if self.recovery_counter >= self.required_recovery_frames:
                    self.state = SystemState.BASAL
                    self.time_entered_floor = None
                    self.recovery_counter = 0
                    print(f"[{time.strftime('%X')}] Emergencia resuelta: Sujeto de pie.")
            else:
                self.recovery_counter = 0

        return self.state, trigger_alarm