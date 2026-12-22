"""
Punto de entrada del sistema de detección de caídas Edge AI.

Orquesta:
    Captura de video/cámara
    -> Pipeline de estimación de postura
    -> Cinemática y FSM
    -> Notificaciones MQTT y Telegram

Al finalizar un video pregrabado, permite mantener activos
Telegram y MQTT hasta que el usuario presione ENTER.
"""

import argparse
import json
import logging
import threading
import time
import uuid

import cv2

from adapters.alert_dispatcher import AlertDispatcher, AlertEvent
from adapters.camera_in import CameraInputAdapter
from adapters.display import draw_hud, draw_skeleton
from adapters.mqtt_out import MqttPublisher
from adapters.telegram_out import (
    TelegramCallbackListener,
    TelegramNotifier,
    caregiver_keyboard,
)

from core.config import Settings
from core.fsm_fall import SystemState
from core.logging_setup import setup_logging
from core.payload import (
    build_fall_payload_dict,
    format_telegram_message,
)
from core.pipeline import DetectionPipeline
from core.sysinfo import cpu_temp_c, rss_mb, sd_notify


log = logging.getLogger("main")

MAX_CAMERA_FAILURES = 30
HEALTH_PERIOD_S = 60.0
WATCHDOG_INTERVAL_S = 5.0


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def parse_source(value):
    """
    Convierte el origen de video a índice de cámara cuando
    corresponde. Si es una ruta, la conserva como texto.
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


def wait_for_telegram_callbacks():
    """
    Espera a que el usuario presione ENTER sin bloquear
    el hilo principal.

    Durante la espera:
- Telegram continúa recibiendo respuestas.
- MQTT permanece conectado.
- AlertDispatcher continúa procesando eventos.
- Se mantiene el watchdog de systemd.

    Si la entrada estándar no está disponible, termina
    la espera mediante EOFError.
    """

    finished = threading.Event()

    def wait_for_enter():
        try:
            input()
        except EOFError:
            log.warning(
                "No hay entrada interactiva disponible. "
                "Se cerrará el sistema."
            )
        finally:
            finished.set()

    print("\n" + "=" * 55)
    print(" VIDEO FINALIZADO")
    print(" TELEGRAM Y MQTT CONTINUAN ACTIVOS")
    print("=" * 55)
    print("Puedes responder los botones de Telegram.")
    print("Las respuestas se registrarán en la bitácora.")
    print("Presiona ENTER para cerrar el sistema.\n")

    input_thread = threading.Thread(
        target=wait_for_enter,
        name="ConsoleInput",
        daemon=True,
    )
    input_thread.start()

    last_watchdog = time.monotonic()

    try:
        while not finished.wait(timeout=1.0):

            now = time.monotonic()

            if now - last_watchdog >= WATCHDOG_INTERVAL_S:
                sd_notify("WATCHDOG=1")
                last_watchdog = now

    except KeyboardInterrupt:
        log.info(
            "Cierre manual solicitado mediante CTRL+C."
        )

    log.info(
        "Finalizada la espera de respuestas de Telegram."
    )


# ============================================================
# PIPELINE PRINCIPAL
# ============================================================

def run_pipeline(
    source,
    settings: Settings,
    headless=False,
    use_picamera=False,
    pace=False,
):
    """
    Ejecuta el sistema completo de detección.

    En cámaras reales, funciona continuamente.

    En videos pregrabados, al llegar al final:
1. Libera la cámara.
2. Mantiene Telegram y MQTT activos.
3. Espera respuestas del cuidador.
4. Se cierra al presionar ENTER.
    """

    # --------------------------------------------------------
    # CONFIGURACIÓN GENERAL
    # --------------------------------------------------------

    device_id = settings.get(
        "app", "device_id", "nodo-hab-01"
    )

    location = settings.get(
        "app", "location", "Habitación"
    )

    notify_mode = settings.get(
        "app", "notify_mode", "direct"
    ).lower()

    keep_listener_after_video = settings.get(
        "app", "keep_listener_after_video", True
    )

    is_live = (
        use_picamera
        or isinstance(source, int)
    )

    # --------------------------------------------------------
    # CÁMARA Y ESTIMACIÓN DE POSTURA
    # --------------------------------------------------------

    camera = CameraInputAdapter(
        source=source,
        use_picamera=use_picamera,

        width=settings.get(
            "app", "frame_width", 640
        ),

        height=settings.get(
            "app", "frame_height", 480
        ),

        fps=settings.get(
            "app", "fps", 15
        ),

        min_detection_confidence=settings.get(
            "pose", "min_detection_confidence", 0.75
        ),

        min_presence_confidence=settings.get(
            "pose", "min_presence_confidence", 0.75
        ),

        min_tracking_confidence=settings.get(
            "pose", "min_tracking_confidence", 0.7
        ),

        low_light_enhance=settings.get(
            "pose", "low_light_enhance", True
        ),

        low_light_threshold=settings.get(
            "pose", "low_light_threshold", 70.0
        ),
    )

    pipeline = DetectionPipeline.from_settings(settings)

    fsm_window = pipeline.fsm.immobility_threshold_sec

    # --------------------------------------------------------
    # PUBLICADOR MQTT
    # --------------------------------------------------------

    mqtt_cfg = lambda key, default: settings.get(
        "mqtt", key, default
    )

    mqtt_pub = MqttPublisher(
        broker=mqtt_cfg("broker", "localhost"),
        port=mqtt_cfg("port", 1883),

        topic=mqtt_cfg(
            "topic", "fall_detection/edge"
        ),

        client_id=mqtt_cfg(
            "client_id", "fall_detector_01"
        ),

        username=mqtt_cfg("username", ""),
        password=mqtt_cfg("password", ""),

        use_tls=mqtt_cfg("use_tls", False),

        ca_certs=mqtt_cfg("ca_certs", ""),
    )

    mqtt_pub.start()

    # --------------------------------------------------------
    # TELEGRAM
    # --------------------------------------------------------

    token, chat_id = settings.telegram_credentials()

    notifier = (
        TelegramNotifier(token, chat_id)
        if token and chat_id
        else None
    )

    if notifier is None:
        log.warning(
            "Credenciales de Telegram ausentes. "
            "Solo se publicará mediante MQTT."
        )

    direct = notify_mode == "direct"

    if notify_mode not in ("direct", "bridge"):
        log.warning(
            "notify_mode desconocido: %s. "
            "Se utilizará direct.",
            notify_mode,
        )
        direct = True

    # --------------------------------------------------------
    # DESPACHADOR DE EVENTOS
    # --------------------------------------------------------

    dispatcher = AlertDispatcher(
        mqtt_pub,
        notifier if direct else None,
    )

    dispatcher.start()

    # --------------------------------------------------------
    # RECEPCIÓN DE RESPUESTAS DEL CUIDADOR
    # --------------------------------------------------------

    def on_caregiver_response(action, event_id, who):

        if action == "ack":
            status = "EN_CAMINO"

        elif action == "false_alarm":
            status = "FALSA_ALARMA"

        else:
            log.warning(
                "Acción de Telegram desconocida: %s",
                action,
            )
            return

        log.info(
            "Respuesta del cuidador: %s | "
            "Usuario: %s | Evento: %s",
            status,
            who,
            event_id,
        )

        payload = build_fall_payload_dict(
            device_id,
            "CAREGIVER_RESPONSE",
            status,
            0.0,
            location=location,
            event_id=event_id,
            extra={
                "responder": who,
            },
        )

        dispatcher.submit(
            AlertEvent(
                "CAREGIVER_RESPONSE",
                json.dumps(payload, ensure_ascii=False),
                None,
            )
        )

    # IMPORTANTE:
    # El listener se inicia antes del procesamiento del video
    # y solo se detiene después de la espera posterior al video.

    listener = None

    if notifier and direct:

        listener = TelegramCallbackListener(
            notifier,
            chat_id,
            on_caregiver_response,
        )

        listener.start()

        log.info(
            "Receptor de respuestas de Telegram iniciado."
        )

    # --------------------------------------------------------
    # GENERACIÓN DE ALERTAS
    # --------------------------------------------------------

    def emit(
        event_type,
        status,
        immobility,
        theta,
        posture,
        with_buttons,
    ):

        t_conf = time.monotonic()

        event_id = uuid.uuid4().hex[:8]

        data = build_fall_payload_dict(
            device_id,
            event_type,
            status,
            immobility,
            theta,
            location=location,
            posture=posture,
            event_id=event_id,
        )

        markup = (
            caregiver_keyboard(event_id)
            if with_buttons
            else None
        )

        dispatcher.submit(
            AlertEvent(
                event_type,
                json.dumps(
                    data,
                    ensure_ascii=False,
                ),
                format_telegram_message(data),
                markup,
                t_confirmed=t_conf,
            )
        )

        log.info(
            "Evento generado: %s | ID: %s",
            event_type,
            event_id,
        )

    # --------------------------------------------------------
    # CONTROL DEL PROCESAMIENTO
    # --------------------------------------------------------

    log.info(
        "Iniciando procesamiento. "
        "Fuente=%s | Modo=%s",
        source,
        notify_mode,
    )

    sd_notify("READY=1")

    prev = time.monotonic()

    fps = 0.0
    failures = 0

    last_wd = 0.0
    last_health = 0.0

    frames = 0

    video_fps = 0.0
    if pace and not is_live:
        cap_obj = getattr(camera, "cap", None)
        if cap_obj is not None and hasattr(cap_obj, "get"):
            video_fps = float(cap_obj.get(cv2.CAP_PROP_FPS) or 0.0)
        if video_fps <= 1.0 or video_fps > 120.0:
            video_fps = float(settings.get("app", "fps", 15) or 15)
    frame_period = (
        (1.0 / video_fps)
        if (pace and not is_live and video_fps > 0)
        else 0.0
    )

    # Indica que el procesamiento terminó normalmente
    # porque acabó un archivo de video o se presionó Q.
    video_finished = False

    try:

        # ====================================================
        # BUCLE DE PROCESAMIENTO
        # ====================================================

        while True:

            frame_start = time.monotonic()
            now = frame_start

            # Watchdog de systemd
            if now - last_wd >= WATCHDOG_INTERVAL_S:

                sd_notify("WATCHDOG=1")

                last_wd = now

            # ------------------------------------------------
            # CAPTURA
            # ------------------------------------------------

            res = camera.read()

            if not res.ok:

                if not is_live:

                    log.info(
                        "Fin del video pregrabado."
                    )

                    video_finished = True

                    break

                failures += 1

                log.warning(
                    "Sin imagen de la cámara (%d/%d)",
                    failures,
                    MAX_CAMERA_FAILURES,
                )

                if failures >= MAX_CAMERA_FAILURES:

                    raise RuntimeError(
                        "Cámara no disponible: "
                        "se reinicia el servicio."
                    )

                time.sleep(1.0)

                camera.reopen()

                continue

            failures = 0

            # ------------------------------------------------
            # FPS
            # ------------------------------------------------

            now = time.monotonic()

            inst = (
                1.0 / (now - prev)
                if now > prev
                else 0.0
            )

            fps = (
                inst
                if fps == 0.0
                else 0.9 * fps + 0.1 * inst
            )

            prev = now

            frames += 1

            # ------------------------------------------------
            # PIPELINE CINEMÁTICO Y FSM
            # ------------------------------------------------

            h, w = res.frame.shape[:2]

            r = pipeline.process(
                res.landmarks,
                w,
                h,
                res.timestamp_s,
            )

            out = r.fsm

            theta = (
                r.features.theta_deg
                if r.features is not None
                else None
            )

            # ------------------------------------------------
            # DETECCIÓN Y NOTIFICACIÓN
            # ------------------------------------------------

            if out.alarm:

                emit(
                    "FALL_DETECTED",
                    "CRITICAL",
                    out.immobility_sec,
                    theta,
                    r.posture.value,
                    with_buttons=True,
                )

            elif out.recovered:

                emit(
                    "FALL_RESOLVED",
                    "NORMAL",
                    0.0,
                    theta,
                    r.posture.value,
                    with_buttons=False,
                )

            # out.cancelled:
            # El sujeto se incorporó antes de la ventana.
            # Se cancela silenciosamente según HU-01.

            # ------------------------------------------------
            # MONITORIZACIÓN DEL HARDWARE
            # ------------------------------------------------

            if now - last_health > HEALTH_PERIOD_S:

                last_health = now

                temp = cpu_temp_c()
                mem = rss_mb()

                log.info(
                    "Salud: FPS=%.1f | Temperatura=%s | "
                    "RAM=%s | Eventos pendientes=%d",
                    fps,
                    (
                        f"{temp:.0f}°C"
                        if temp is not None
                        else "n/d"
                    ),
                    (
                        f"{mem:.0f}MB"
                        if mem is not None
                        else "n/d"
                    ),
                    dispatcher.pending_count(),
                )

                if temp is not None and temp > 75.0:

                    log.warning(
                        "Temperatura %.0f°C supera "
                        "el límite de 75°C (RNF-10)",
                        temp,
                    )

            # ------------------------------------------------
            # INTERFAZ GRÁFICA
            # ------------------------------------------------

            if not headless:

                if r.pose is not None:

                    draw_skeleton(
                        res.frame,
                        r.pose,
                    )

                    theta_text = (
                        f"{theta:.1f}°"
                        if theta is not None
                        else "n/d"
                    )

                    if r.features is not None:

                        vy = r.features.vy_norm

                        aspect = (
                            r.features.aspect_ratio
                            if r.features.aspect_ratio is not None
                            else 0.0
                        )

                        lines = [
                            (
                                f"FSM: {out.state.value} | "
                                f"Postura: {r.posture.value} | "
                                f"FPS: {fps:.0f}"
                            ),
                            (
                                f"Angulo: {theta_text} | "
                                f"Vy: {vy:+.2f} | "
                                f"R: {aspect:.2f}"
                            ),
                        ]

                    else:

                        lines = [
                            f"FSM: {out.state.value}",
                            f"Postura: {r.posture.value}",
                            f"Angulo: {theta_text}",
                        ]

                else:

                    lines = [
                        f"Pose no detectada | "
                        f"FSM: {out.state.value}"
                    ]

                if out.state in (
                    SystemState.INMOVILIDAD,
                    SystemState.ALARMA,
                ):

                    lines.append(
                        f"En suelo: {out.immobility_sec:.1f}s "
                        f"/ {fsm_window:.1f}s"
                    )

                color = (
                    (0, 255, 0)
                    if out.state is SystemState.NORMAL
                    else (0, 0, 255)
                )

                draw_hud(
                    res.frame,
                    lines,
                    color,
                )

                cv2.imshow(
                    "Monitoreo Edge AI - Depuracion",
                    res.frame,
                )

                if frame_period > 0.0:
                    elapsed = time.monotonic() - frame_start
                    remaining = frame_period - elapsed
                    if remaining > 0.0:
                        time.sleep(remaining)

                key = cv2.waitKey(1) & 0xFF

                if key == ord("q"):

                    log.info(
                        "Procesamiento detenido mediante Q."
                    )

                    if not is_live:
                        video_finished = True

                    break

    finally:

        # ====================================================
        # CIERRE DEL PROCESAMIENTO DE VIDEO
        # ====================================================

        log.info(
            "Finalizando procesamiento. "
            "Cuadros procesados: %d",
            frames,
        )

        # Liberar cámara: ya no necesitamos capturar imágenes.
        camera.release()

        # Cerrar la ventana antes de esperar respuestas.
        if not headless:
            cv2.destroyAllWindows()

        # ====================================================
        # ESPERA DE RESPUESTAS DE TELEGRAM
        # ====================================================

        should_wait = (
            video_finished
            and listener is not None
            and keep_listener_after_video
        )

        if should_wait:

            log.info(
                "Manteniendo Telegram y MQTT activos "
                "después del video."
            )

            wait_for_telegram_callbacks()

        elif video_finished and keep_listener_after_video:

            log.warning(
                "No se mantendrá la espera porque no existe "
                "un receptor de Telegram activo. "
                "Revisa las credenciales y notify_mode."
            )

        # ====================================================
        # CIERRE ORDENADO DE LOS SERVICIOS
        # ====================================================

        log.info(
            "Deteniendo receptor de Telegram..."
        )

        if listener:
            listener.stop()

        log.info(
            "Deteniendo despachador de alertas..."
        )

        dispatcher.stop(
            flush_timeout=5.0
        )

        log.info(
            "Deteniendo publicador MQTT..."
        )

        mqtt_pub.stop()

        log.info(
            "Sistema cerrado correctamente."
        )


# ============================================================
# FUNCIÓN PRINCIPAL
# ============================================================

def main():

    ap = argparse.ArgumentParser(
        description="Detección de caídas Edge AI"
    )

    ap.add_argument(
        "--config",
        help=(
            "Ruta a settings.ini "
            "(por defecto config/settings.ini)"
        ),
    )

    ap.add_argument(
        "--source",
        help="Índice de cámara (0) o ruta a un video",
    )

    ap.add_argument(
        "--headless",
        action="store_true",
        help="Ejecutar sin ventana de depuración",
    )

    ap.add_argument(
        "--pace",
        action="store_true",
        help="Respetar el ritmo de FPS del video solo para demos/grabación",
    )

    ap.add_argument(
        "--picamera",
        action="store_true",
        help="Utilizar cámara CSI de Raspberry Pi (picamera2)",
    )

    args = ap.parse_args()

    # --------------------------------------------------------
    # CONFIGURACIÓN
    # --------------------------------------------------------

    settings = Settings.load(args.config)

    setup_logging(
        settings.get(
            "logging", "level", "INFO"
        ),

        settings.get(
            "logging", "file", "logs/fall_detector.log"
        ),

        settings.get(
            "logging", "max_bytes", 1_000_000
        ),

        settings.get(
            "logging", "backups", 5
        ),
    )

    # --------------------------------------------------------
    # ORIGEN DE VIDEO
    # --------------------------------------------------------

    source = (
        parse_source(args.source)
        if args.source is not None
        else settings.get(
            "app", "camera_index", 0
        )
    )

    headless = (
        args.headless
        or settings.get(
            "app", "headless", False
        )
    )

    # --------------------------------------------------------
    # EJECUCIÓN
    # --------------------------------------------------------

    run_pipeline(
        source,
        settings,
        headless=headless,
        use_picamera=args.picamera,
        pace=args.pace,
    )


if __name__ == "__main__":
    main()