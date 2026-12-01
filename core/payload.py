"""Carga útil JSON (solo texto, RF-08/RNF-02) y formato del mensaje de Telegram."""
import html
import json
from datetime import datetime, timezone


def build_fall_payload_dict(device_id, event_type, status, immobility_time_sec,
                            angle_deg=None, location=None, posture=None,
                            event_id=None, extra=None) -> dict:
    confidence = 0.0
    if angle_deg is not None:
        confidence = round(max(0.0, min(1.0, angle_deg / 90.0)), 2)
    data = {
        "device_id": device_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "confidence": confidence,
        "status": status,
        "fsm_immobility_time_sec": round(float(immobility_time_sec), 1),
    }
    if event_id:
        data["event_id"] = event_id
    if location:
        data["location"] = location
    if posture:
        data["posture"] = posture
    if extra:
        data.update(extra)
    return data


def build_fall_payload(*args, **kwargs) -> str:
    return json.dumps(build_fall_payload_dict(*args, **kwargs), ensure_ascii=False)


def _local_time(iso_ts: str) -> str:
    try:
        return datetime.fromisoformat(iso_ts).astimezone().strftime("%d-%m-%Y %H:%M:%S")
    except (ValueError, TypeError):
        return str(iso_ts)


def format_telegram_message(data: dict) -> str | None:
    """Mensaje HTML con hora y lugar (HU-02). Devuelve None si el evento no se notifica."""
    esc = lambda v: html.escape(str(v))
    when = esc(_local_time(data.get("timestamp")))
    place = esc(data.get("location", "No especificado"))
    device = esc(data.get("device_id", "?"))
    event = data.get("event_type")

    if event == "FALL_DETECTED":
        return (
            "🚨 <b>ALERTA MÉDICA CRÍTICA</b>\n\n"
            "Se detectó una caída con inmovilidad prolongada.\n"
            f"🕒 Hora: {when}\n📍 Lugar: {place}\n📟 Equipo: {device}\n"
            f"⏱ Inmovilidad: {data.get('fsm_immobility_time_sec', 0):.1f} s\n\n"
            "Por favor, asista de inmediato."
        )
    if event == "FALL_RESOLVED":
        return (
            "✅ <b>FALSA ALARMA / RECUPERACIÓN</b>\n\n"
            "El sujeto ha recuperado la verticalidad.\n"
            f"🕒 Hora: {when}\n📍 Lugar: {place}\n📟 Equipo: {device}"
        )
    return None
