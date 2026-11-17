import math
import time
import cv2
from adapters.camera_in import CameraInputAdapter
from core.kinematics import KinematicCalculator
from core.fsm_fall import FallStateMachine, SystemState
import configparser
from adapters.telegram_out import TelegramNotifier

# Definición de las aristas del grafo corporal (pares de índices de MediaPipe)
POSE_CONNECTIONS = [
    (11, 12),           # Hombro izquierdo - hombro derecho
    (11, 13), (13, 15), # Brazo izquierdo (hombro -> codo -> muñeca)
    (12, 14), (14, 16), # Brazo derecho (hombro -> codo -> muñeca)
    (11, 23), (12, 24), # Tronco (hombros a caderas)
    (23, 24),           # Cadera izquierda - cadera derecha
    (23, 25), (25, 27), # Pierna izquierda (cadera -> rodilla -> tobillo)
    (24, 26), (26, 28)  # Pierna derecha (cadera -> rodilla -> tobillo)
]

def draw_skeleton(frame, landmarks):
    h, w, _ = frame.shape

    # 1. Dibujar aristas (líneas / huesos)
    for start_idx, end_idx in POSE_CONNECTIONS:
        pt1 = landmarks[start_idx]
        pt2 = landmarks[end_idx]
        
        # Filtro de visibilidad básica
        if pt1.visibility > 0.4 and pt2.visibility > 0.4:
            x1, y1 = int(pt1.x * w), int(pt1.y * h)
            x2, y2 = int(pt2.x * w), int(pt2.y * h)
            cv2.line(frame, (x1, y1), (x2, y2), (0, 255, 255), 2)  # Línea amarilla

    # 2. Dibujar nodos (círculos / articulaciones)
    for idx, lm in enumerate(landmarks):
        if idx in [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28] and lm.visibility > 0.4:
            cx, cy = int(lm.x * w), int(lm.y * h)
            cv2.circle(frame, (cx, cy), 4, (0, 0, 255), -1)          # Punto rojo
            cv2.circle(frame, (cx, cy), 6, (255, 255, 255), 1)        # Borde blanco

def run_pipeline(video_path=0):
    camera = CameraInputAdapter(source=video_path)
    calculator = KinematicCalculator()
    fsm = FallStateMachine(immobility_threshold_sec=5.0, angle_fall_threshold=35.0)

    print(f"[*] Iniciando procesamiento sobre: {video_path}")
    prev_time = time.monotonic()
    is_video_file = not isinstance(video_path, int)
    video_fps = float(camera.cap.get(cv2.CAP_PROP_FPS)) if is_video_file else 25.0
    if not math.isfinite(video_fps) or video_fps <= 0:
        video_fps = 25.0
    video_frame_index = 0

    config = configparser.ConfigParser()
    config.read('config/settings.ini')

    notifier = TelegramNotifier(
        bot_token=config['TELEGRAM']['bot_token'], 
        chat_id=config['TELEGRAM']['chat_id']
)
    alerta_enviada = False

    while True:
        ret, landmarks, frame = camera.get_frame_landmarks()
        if not ret:
            print("[*] Fin del video o flujo desconectado.")
            break

        processing_time = time.monotonic()
        fps = 1.0 / (processing_time - prev_time) if (processing_time - prev_time) > 0 else 0.0
        prev_time = processing_time

        if is_video_file:
            current_time = video_frame_index / video_fps
            video_frame_index += 1
        else:
            current_time = processing_time

        state_label = "BASAL"
        floor_timer_text = ""

        # Validar si el esqueleto detectado tiene el tronco realmente visible (evitar fantasmas)
        # Validar si el esqueleto detectado tiene proporciones humanas reales
        valid_pose = False
        if landmarks:
            # Puntos clave del tronco
            sh_l, sh_r = landmarks[11], landmarks[12]
            hip_l, hip_r = landmarks[23], landmarks[24]

            # 1. Verificar visibilidad mínima del tronco
            vis_ok = all(pt.visibility > 0.5 for pt in [sh_l, sh_r, hip_l, hip_r])

            # 2. Calcular longitud normalizada del torso (distancia hombros-caderas)
            mid_sh_y = (sh_l.y + sh_r.y) / 2.0
            mid_hip_y = (hip_l.y + hip_r.y) / 2.0
            mid_sh_x = (sh_l.x + sh_r.x) / 2.0
            mid_hip_x = (hip_l.x + hip_r.x) / 2.0

            torso_length = ((mid_hip_x - mid_sh_x)**2 + (mid_hip_y - mid_sh_y)**2)**0.5

            # Un torso humano real debe medir al menos 8% del campo visual (0.08)
            if vis_ok and torso_length >= 0.08:
                valid_pose = True

        if valid_pose:
            # Dibujar el esqueleto solo sobre una persona real
            draw_skeleton(frame, landmarks)

            mid_shoulder = [mid_sh_x, mid_sh_y]
            mid_hip = [mid_hip_x, mid_hip_y]

            angle = calculator.calculate_spine_angle(mid_shoulder, mid_hip)
            state, trigger = fsm.process_frame_data(angle, current_time=current_time)
            state_label = state.value

            if fsm.state == SystemState.VERIFICACION and fsm.time_entered_floor is not None:
                elapsed = current_time - fsm.time_entered_floor
                floor_timer_text = (
                    f" | En suelo: {elapsed:.1f}s / "
                    f"{fsm.immobility_threshold_sec:.1f}s"
                )

            color = (0, 255, 0) if state_label == "BASAL" else (0, 0, 255)
            cv2.putText(frame, f"FSM: {state_label}{floor_timer_text} | Angulo: {int(angle)} deg | FPS: {int(fps)}", 
                        (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        else:
            state, _ = fsm.process_frame_data(None, current_time=current_time)
            state_label = state.value

            if fsm.state == SystemState.VERIFICACION and fsm.time_entered_floor is not None:
                elapsed = current_time - fsm.time_entered_floor
                floor_timer_text = (
                    f" | En suelo: {elapsed:.1f}s / "
                    f"{fsm.immobility_threshold_sec:.1f}s"
                )

            cv2.putText(frame, f"Pose no detectada | FSM: {state_label}{floor_timer_text}", (20, 30), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (128, 128, 128), 2)

        if state == SystemState.EMERGENCIA and not alerta_enviada:
            mensaje = (
                "*ALERTA MÉDICA CRÍTICA*\n\n"
                "Se ha detectado una caída prolongada (inmovilidad confirmada). "
                "Por favor, asista de inmediato."
            )
            notifier.send_alert(mensaje)
            alerta_enviada = True
        elif state == SystemState.BASAL and alerta_enviada:
            notifier.send_alert(
                "*FALSA ALARMA / RECUPERACIÓN* \n\n"
                "El sujeto ha recuperado la verticalidad."
            )
            alerta_enviada = False

        cv2.imshow("Monitoreo Edge AI - Depuracion", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    camera.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    run_pipeline("data/kaggle/fall_0001.mp4")  