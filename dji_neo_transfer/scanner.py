"""Detección de DJI Neo y escaneo/agrupación de archivos multimedia."""

from dataclasses import dataclass, field
from datetime import datetime
import getpass
from pathlib import Path
import re
import shutil
from typing import Optional

VIDEO_EXTS = {".mp4", ".mov"}
PHOTO_EXTS = {".jpg", ".jpeg", ".dng"}
DJI_NAME_RE = re.compile(r"^DJI_(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})_(\d+)")


@dataclass
class DeviceInfo:
    mount_path: Path
    name: str
    total_bytes: int
    used_bytes: int
    free_bytes: int


@dataclass
class MediaItem:
    stem: str
    kind: str  # "video" | "photo"
    primary_path: Path
    timestamp: datetime
    size_bytes: int
    srt_path: Optional[Path] = None
    m4a_path: Optional[Path] = None
    already_transferred: bool = False
    duration_sec: Optional[float] = None
    selected: bool = field(default=True)

    @property
    def total_size_bytes(self) -> int:
        total = self.size_bytes
        if self.srt_path and self.srt_path.exists():
            total += self.srt_path.stat().st_size
        if self.m4a_path and self.m4a_path.exists():
            total += self.m4a_path.stat().st_size
        return total

    @property
    def date_folder(self) -> str:
        return self.timestamp.strftime("%Y-%m-%d")

    @property
    def display_date(self) -> str:
        return self.timestamp.strftime("%d/%m/%Y %H:%M:%S")

    @property
    def has_audio(self) -> bool:
        return self.m4a_path is not None

    @property
    def has_srt(self) -> bool:
        return self.srt_path is not None


def _looks_like_dji_storage(path: Path) -> bool:
    if not path.is_dir():
        return False
    dcim = path / "DCIM"
    if not dcim.is_dir():
        return False
    if path.name == "InternalSto":
        return True
    if any(dcim.glob("DJI_*")):
        return True
    if (path / "MISC" / "THM").is_dir():
        return True
    return False


def find_dji_neo_mount() -> Optional[DeviceInfo]:
    """Busca el almacenamiento interno del DJI Neo montado en Linux."""
    user = getpass.getuser()
    candidates: list[Path] = [
        Path("/media") / user / "InternalSto",
        Path("/run/media") / user / "InternalSto",
    ]
    for base in (Path("/media") / user, Path("/run/media") / user, Path("/mnt")):
        if base.is_dir():
            try:
                for entry in sorted(base.iterdir()):
                    if entry not in candidates:
                        candidates.append(entry)
            except PermissionError:
                pass

    for candidate in candidates:
        if _looks_like_dji_storage(candidate):
            usage = shutil.disk_usage(candidate)
            return DeviceInfo(
                mount_path=candidate,
                name=f"DJI Neo ({candidate.name})",
                total_bytes=usage.total,
                used_bytes=usage.used,
                free_bytes=usage.free,
            )
    return None


def parse_dji_timestamp(path: Path) -> datetime:
    """Extrae fecha/hora del nombre DJI_YYYYMMDDHHMMSS_... o usa mtime."""
    match = DJI_NAME_RE.match(path.stem)
    if match:
        try:
            year, month, day, hour, minute, second = map(int, match.groups()[:6])
            return datetime(year, month, day, hour, minute, second)
        except ValueError:
            pass
    return datetime.fromtimestamp(path.stat().st_mtime)


def _is_already_in_dest(item: MediaItem, dest_dir: Path) -> bool:
    if not dest_dir.exists():
        return False
    filename = item.primary_path.name
    possible_targets = [
        dest_dir / filename,
        dest_dir / item.date_folder / filename,
    ]
    for target in possible_targets:
        if target.is_file():
            target_size = target.stat().st_size
            # Si se fusionó el audio m4a, el MP4 destino será ligeramente mayor que el origen.
            if target_size == item.size_bytes:
                return True
            if item.kind == "video" and item.m4a_path and target_size >= item.size_bytes:
                return True
    return False


def scan_media(mount_path: Path, dest_dir: Optional[Path] = None) -> list[MediaItem]:
    """Escanea DCIM y agrupa vídeos con sus archivos .SRT y .m4a asociados."""
    dcim = mount_path / "DCIM"
    if not dcim.is_dir():
        dcim = mount_path

    primaries: dict[tuple[Path, str], Path] = {}
    companions: dict[tuple[Path, str], dict[str, Path]] = {}

    for path in dcim.rglob("*"):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        key = (path.parent, path.stem)
        if ext in VIDEO_EXTS or ext in PHOTO_EXTS:
            # Preferir DNG sobre JPG si ambos existen? Guardamos cada uno o agrupamos si distinto
            if ext in VIDEO_EXTS:
                primaries[key] = path
            else:
                primaries[(path.parent, path.name)] = path
        elif ext in {".srt", ".m4a"}:
            companions.setdefault(key, {})[ext] = path

    items: list[MediaItem] = []
    for key, primary_path in primaries.items():
        ext = primary_path.suffix.lower()
        kind = "video" if ext in VIDEO_EXTS else "photo"
        comp_key = (primary_path.parent, primary_path.stem)
        comp = companions.get(comp_key, {}) if kind == "video" else {}
        stat = primary_path.stat()
        item = MediaItem(
            stem=primary_path.stem,
            kind=kind,
            primary_path=primary_path,
            timestamp=parse_dji_timestamp(primary_path),
            size_bytes=stat.st_size,
            srt_path=comp.get(".srt"),
            m4a_path=comp.get(".m4a"),
        )
        if dest_dir is not None:
            item.already_transferred = _is_already_in_dest(item, dest_dir)
            item.selected = not item.already_transferred
        items.append(item)

    items.sort(key=lambda x: x.timestamp, reverse=True)
    return items


def format_bytes(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            if unit in ("B", "KB"):
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"
