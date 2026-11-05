import time
from enum import Enum

class SystemState(Enum):
    BASAL = "BASAL"                      # Monitoreo normal
    ALERTA = "ALERTA_CINEMATICA"         # Caída brusca detectada
    VERIFICACION = "VERIFICACION"       # En el suelo esperando ventana de tiempo
    EMERGENCIA = "EMERGENCIA_DISPARADA"  # Inmovilidad prolongada confirmada

class FallStateMachine:
    def __init__(self, immobility_threshold_sec=10.0, angle_fall_threshold=35.0):
        self.state = SystemState.BASAL
        self.immobility_threshold_sec = immobility_threshold_sec
        self.angle_fall_threshold = angle_fall_threshold
        
        self.time_entered_floor = None
        self.emergency_reported = False

    def process_frame_data(self, spine_angle, is_person_moving=False):
        """
        Evalúa el estado actual según el ángulo espinal y el movimiento.
        Retorna el estado actual del sistema y un flag si hay emergencia activa.
        """
        current_time = time.time()
        trigger_alarm = False

        is_horizontal = spine_angle <= self.angle_fall_threshold

        if self.state == SystemState.BASAL:
            if is_horizontal:
                # Transición a Alerta -> Verificación
                self.state = SystemState.VERIFICACION
                self.time_entered_floor = current_time
                self.emergency_reported = False
                print(f"[{time.strftime('%X')}] Colapso detectado. Iniciando ventana de verificación...")

        elif self.state == SystemState.VERIFICACION:
            # Si el usuario recupera la verticalidad (se levanta)
            if not is_horizontal:
                self.state = SystemState.BASAL
                self.time_entered_floor = None
                print(f"[{time.strftime('%X')}] Usuario se incorporó. Alarma cancelada (Falso positivo evitado).")
            else:
                elapsed_floor_time = current_time - self.time_entered_floor
                
                # Si supera el tiempo de espera en el piso (ej. 10 s)
                if elapsed_floor_time >= self.immobility_threshold_sec:
                    self.state = SystemState.EMERGENCIA
                    trigger_alarm = True
                    print(f"[{time.strftime('%X')}] EMERGENCIA: Inmovilidad de {int(elapsed_floor_time)}s confirmada.")

        elif self.state == SystemState.EMERGENCIA:
            # Si se levantó después del disparo de la emergencia
            if not is_horizontal:
                self.state = SystemState.BASAL
                self.time_entered_floor = None
                self.emergency_reported = False
                print(f"[{time.strftime('%X')}] Sistema restablecido a estado BASAL.")

        return self.state, trigger_alarm