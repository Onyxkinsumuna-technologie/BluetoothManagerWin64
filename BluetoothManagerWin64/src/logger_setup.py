"""Configuration des logs : fichier rotatif + relais vers l'interface graphique."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_NAME = "BluetoothManagerWin64"
LOGGER_NAME = "btm"


def log_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    path = Path(base) / APP_NAME / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


class CallbackHandler(logging.Handler):
    """Envoie chaque ligne de log formatée à une fonction (ex. zone de texte Tk)."""

    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.callback(self.format(record), record.levelno)
        except Exception:  # un log ne doit jamais faire planter l'application
            pass


def setup_logging() -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                            "%Y-%m-%d %H:%M:%S")
    try:
        fh = RotatingFileHandler(log_dir() / "btmanager.log", maxBytes=1_000_000,
                                 backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except OSError:
        pass  # dossier non inscriptible : on continue avec l'interface seule
    return logger


def make_gui_formatter() -> logging.Formatter:
    return logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S")
