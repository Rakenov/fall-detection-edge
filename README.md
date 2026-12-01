# Fall Detection Edge

Detección de caídas en tiempo real para adultos mayores con Python, OpenCV, MediaPipe y MQTT,
con privacidad por diseño (Cero-Disco) y alertas por Telegram.

## Estructura

```
core/       lógica de negocio sin E/S: kinematics, pose_filter, fsm_fall, posture, payload, pipeline
adapters/   camera_in, mqtt_out, telegram_out, alert_dispatcher, display
config/     settings.example.ini  (copiar a settings.ini)
tools/      evaluate_dataset.py, mqtt_telegram_bridge.py
deploy/     fall-detector.service (systemd + watchdog)
tests/      pruebas unitarias e integración (pytest)
main.py     punto de entrada
```

## Instalación

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/settings.example.ini config/settings.ini   # editar credenciales y parámetros
```

Las credenciales de Telegram pueden darse también por `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`.

## Ejecución

```bash
python main.py                              # webcam (camera_index), con ventana de depuración
python main.py --source data/video.mp4      # video grabado
python main.py --headless --picamera        # Raspberry Pi con cámara CSI
```

## Pruebas y evaluación

```bash
pytest
python tools/evaluate_dataset.py data/urfd --out resultados.csv   # data/urfd/fall/*.mp4 y data/urfd/adl/*.mp4
```

## FSM (5 estados)

`NORMAL → DESCENSO (Vy > Vumbral) → IMPACTO (θ > 60° ∧ R > 1) → INMOVILIDAD (5 s) → ALARMA`.
Si el sujeto se incorpora (θ < 45° durante 5 cuadros) vuelve a `NORMAL`; antes de la alarma se cancela en silencio.

## Despliegue en Raspberry Pi

`deploy/fall-detector.service` (reinicio automático y watchdog). Para el flujo nodo → Mosquitto → Telegram,
usar `notify_mode = bridge` y ejecutar `python tools/mqtt_telegram_bridge.py` junto al broker.
