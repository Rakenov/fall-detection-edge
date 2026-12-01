"""Carga de configuración desde config/settings.ini (RF-13) con valores por defecto."""
import configparser
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "settings.ini"


class Settings:
    def __init__(self, parser: configparser.ConfigParser):
        self._cp = parser

    @classmethod
    def load(cls, path=None, required=True):
        path = Path(path) if path else DEFAULT_CONFIG
        cp = configparser.ConfigParser()
        found = cp.read(path, encoding="utf-8")
        if not found and required:
            raise FileNotFoundError(
                f"No se encontró {path}. Copia config/settings.example.ini a "
                f"config/settings.ini y edítalo."
            )
        return cls(cp)

    @classmethod
    def from_dict(cls, data: dict):
        cp = configparser.ConfigParser()
        cp.read_dict(data)
        return cls(cp)

    def get(self, section, key, default=None):
        """Devuelve el valor tipado según el tipo de `default` (bool/int/float/str)."""
        raw = self._cp.get(section, key, fallback=None)
        if raw is None or raw.strip() == "":
            return default
        raw = raw.strip()
        if isinstance(default, bool):
            return raw.lower() in ("1", "true", "yes", "on", "si", "sí")
        if isinstance(default, int):
            return int(float(raw))
        if isinstance(default, float):
            return float(raw)
        return raw

    def telegram_credentials(self):
        """Las variables de entorno tienen prioridad sobre settings.ini."""
        token = os.environ.get("TELEGRAM_BOT_TOKEN") or self.get("TELEGRAM", "bot_token", "")
        chat_id = os.environ.get("TELEGRAM_CHAT_ID") or self.get("TELEGRAM", "chat_id", "")
        if token.upper().startswith("REEMPLAZAR") or chat_id.upper().startswith("REEMPLAZAR"):
            return "", ""
        return token, chat_id
