"""Gestión de configuración persistente para DJI Neo Transfer."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path


def _default_dest_dir() -> str:
    videos_es = Path.home() / "Vídeos"
    videos_en = Path.home() / "Videos"
    base = videos_es if videos_es.exists() else videos_en
    if not base.exists():
        base = Path.home()
    return str(base / "DJI Neo")


@dataclass
class AppConfig:
    dest_dir: str = ""
    organize_by_date: bool = True
    copy_srt: bool = True
    merge_audio: bool = True
    keep_m4a_copy: bool = False
    skip_existing: bool = True
    delete_after_transfer: bool = False

    def __post_init__(self) -> None:
        if not self.dest_dir:
            self.dest_dir = _default_dest_dir()


CONFIG_PATH = Path.home() / ".config" / "dji-neo-transfer" / "config.json"


def load_config() -> AppConfig:
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            valid = {k: v for k, v in data.items() if k in AppConfig.__dataclass_fields__}
            return AppConfig(**valid)
        except Exception:
            pass
    return AppConfig()


def save_config(cfg: AppConfig) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
