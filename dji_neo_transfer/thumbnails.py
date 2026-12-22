"""Generación y caché de miniaturas y metadatos de duración."""

import hashlib
from pathlib import Path
import subprocess
from typing import Optional

CACHE_DIR = Path.home() / ".cache" / "dji-neo-transfer" / "thumbs"


def _thumb_path(source_path: Path, size: int) -> Path:
    key = f"{source_path}:{size}".encode("utf-8")
    digest = hashlib.sha1(key).hexdigest()
    return CACHE_DIR / f"{digest}.jpg"


def get_or_create_thumbnail(source_path: Path, kind: str, size: int = 160) -> Optional[Path]:
    """Devuelve la ruta a una miniatura JPEG en caché, creándola con ffmpeg si hace falta."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out = _thumb_path(source_path, size)
    if out.exists() and out.stat().st_size > 0:
        return out

    tmp = out.with_suffix(".tmp.jpg")
    scale_filter = f"scale={size}:-2:force_original_aspect_ratio=decrease"
    if kind == "video":
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            "0.5",
            "-i",
            str(source_path),
            "-frames:v",
            "1",
            "-vf",
            scale_filter,
            "-q:v",
            "4",
            str(tmp),
        ]
    else:
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(source_path),
            "-frames:v",
            "1",
            "-vf",
            scale_filter,
            "-q:v",
            "4",
            str(tmp),
        ]

    try:
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        if res.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
            tmp.replace(out)
            return out
    except Exception:
        pass
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return None


def probe_duration(source_path: Path) -> Optional[float]:
    """Obtiene la duración en segundos de un vídeo usando ffprobe."""
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(source_path),
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            return float(res.stdout.strip())
    except Exception:
        pass
    return None


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return ""
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"
