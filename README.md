# Fall Detection Edge

Sistema de detección de caídas en tiempo real con Python, OpenCV, MediaPipe y MQTT.

## Estructura

- `core/`: lógica de negocio y detección.
- `adapters/`: capturas de cámara y publicación MQTT.
- `config/`: configuración del sistema.
- `main.py`: entrada principal.

## Requisitos

- Python 3.10+
- OpenCV
- MediaPipe
- Paho MQTT

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Ejecución

```bash
python main.py
```

## Configuración

Edite `config/settings.ini` con los valores adecuados para su cámara, MQTT y sensibilidad.
