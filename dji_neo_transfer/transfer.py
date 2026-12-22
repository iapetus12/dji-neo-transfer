"""Lógica de volcado, fusión de audio con ffmpeg, borrado seguro y expulsión."""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import threading
from typing import Callable, Optional

from .config import AppConfig
from .scanner import MediaItem

CHUNK_SIZE = 1024 * 1024  # 1 MB


@dataclass
class TransferProgress:
    current_index: int
    total_items: int
    current_filename: str
    bytes_copied: int
    total_bytes: int
    status_text: str


@dataclass
class TransferResult:
    transferred_count: int
    skipped_count: int
    failed_items: list[tuple[str, str]]
    cancelled: bool


def _copy_file_chunked(
    src: Path,
    dst: Path,
    cancel_event: threading.Event,
    on_bytes: Optional[Callable[[int], None]] = None,
) -> bool:
    """Copia un archivo por bloques a un temporal y lo renombra al finalizar."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.part")
    try:
        with src.open("rb") as fsrc, tmp.open("wb") as fdst:
            while True:
                if cancel_event.is_set():
                    tmp.unlink(missing_ok=True)
                    return False
                buf = fsrc.read(CHUNK_SIZE)
                if not buf:
                    break
                fdst.write(buf)
                if on_bytes:
                    on_bytes(len(buf))
            fdst.flush()
            os.fsync(fdst.fileno())
        shutil.copystat(src, tmp)
        tmp.replace(dst)
        return True
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _mux_video_and_audio(video_src: Path, audio_src: Path, dst: Path) -> bool:
    """Fusiona MP4 + M4A sin recodificar usando ffmpeg."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.stem}.mux.mp4")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_src),
        "-i",
        str(audio_src),
        "-c:v",
        "copy",
        "-c:a",
        "copy",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=300)
        if res.returncode == 0 and tmp.exists() and tmp.stat().st_size >= video_src.stat().st_size:
            shutil.copystat(video_src, tmp)
            tmp.replace(dst)
            return True
    except Exception:
        pass
    tmp.unlink(missing_ok=True)
    return False


def _delete_source_item(item: MediaItem) -> None:
    for path in (item.primary_path, item.srt_path, item.m4a_path):
        if path and path.exists():
            path.unlink()


def transfer_items(
    items: list[MediaItem],
    config: AppConfig,
    cancel_event: threading.Event,
    on_progress: Callable[[TransferProgress], None],
) -> TransferResult:
    """Ejecuta el volcado de los elementos seleccionados."""
    dest_root = Path(config.dest_dir)
    dest_root.mkdir(parents=True, exist_ok=True)

    total_items = len(items)
    total_bytes = sum(it.total_size_bytes for it in items)
    bytes_done = 0
    transferred = 0
    skipped = 0
    failed: list[tuple[str, str]] = []

    for idx, item in enumerate(items, start=1):
        if cancel_event.is_set():
            return TransferResult(transferred, skipped, failed, cancelled=True)

        target_dir = dest_root / item.date_folder if config.organize_by_date else dest_root
        target_primary = target_dir / item.primary_path.name

        if config.skip_existing and item.already_transferred:
            skipped += 1
            bytes_done += item.total_size_bytes
            on_progress(
                TransferProgress(
                    current_index=idx,
                    total_items=total_items,
                    current_filename=item.primary_path.name,
                    bytes_copied=bytes_done,
                    total_bytes=total_bytes,
                    status_text=f"Omitido (ya volcado): {item.primary_path.name}",
                )
            )
            continue

        try:
            merged_ok = False
            if item.kind == "video" and item.m4a_path and config.merge_audio:
                on_progress(
                    TransferProgress(
                        current_index=idx,
                        total_items=total_items,
                        current_filename=item.primary_path.name,
                        bytes_copied=bytes_done,
                        total_bytes=total_bytes,
                        status_text=f"Volcando y fusionando audio: {item.primary_path.name}",
                    )
                )
                merged_ok = _mux_video_and_audio(item.primary_path, item.m4a_path, target_primary)
                if merged_ok:
                    bytes_done += item.size_bytes + item.m4a_path.stat().st_size

            if not merged_ok:
                def _on_chunk(n: int) -> None:
                    nonlocal bytes_done
                    bytes_done += n
                    on_progress(
                        TransferProgress(
                            current_index=idx,
                            total_items=total_items,
                            current_filename=item.primary_path.name,
                            bytes_copied=bytes_done,
                            total_bytes=total_bytes,
                            status_text=f"Copiando: {item.primary_path.name}",
                        )
                    )

                ok = _copy_file_chunked(item.primary_path, target_primary, cancel_event, _on_chunk)
                if not ok:
                    return TransferResult(transferred, skipped, failed, cancelled=True)

                if item.m4a_path and item.m4a_path.exists():
                    target_m4a = target_dir / item.m4a_path.name
                    _copy_file_chunked(item.m4a_path, target_m4a, cancel_event, _on_chunk)
            elif config.keep_m4a_copy and item.m4a_path and item.m4a_path.exists():
                target_m4a = target_dir / item.m4a_path.name
                _copy_file_chunked(item.m4a_path, target_m4a, cancel_event)

            if config.copy_srt and item.srt_path and item.srt_path.exists():
                target_srt = target_dir / item.srt_path.name
                _copy_file_chunked(item.srt_path, target_srt, cancel_event)
                bytes_done += item.srt_path.stat().st_size

            if target_primary.is_file() and target_primary.stat().st_size > 0:
                item.already_transferred = True
                transferred += 1
                if config.delete_after_transfer:
                    _delete_source_item(item)
            else:
                failed.append((item.primary_path.name, "El archivo destino quedó vacío o no existe"))

        except Exception as exc:
            failed.append((item.primary_path.name, str(exc)))

    return TransferResult(transferred, skipped, failed, cancelled=False)


def delete_items_from_drone(items: list[MediaItem]) -> tuple[int, list[tuple[str, str]]]:
    """Borra los archivos seleccionados del almacenamiento del DJI Neo."""
    deleted = 0
    errors: list[tuple[str, str]] = []
    for item in items:
        try:
            _delete_source_item(item)
            deleted += 1
        except Exception as exc:
            errors.append((item.primary_path.name, str(exc)))
    return deleted, errors


def eject_device(mount_path: Path) -> tuple[bool, str]:
    """Desmonta de forma segura el almacenamiento del DJI Neo."""
    try:
        res = subprocess.run(
            ["gio", "mount", "-u", str(mount_path)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0:
            return True, "DJI Neo expulsado de forma segura. Ya puedes desconectar el cable USB."
    except Exception:
        pass

    try:
        res = subprocess.run(
            ["umount", str(mount_path)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0:
            return True, "DJI Neo expulsado de forma segura. Ya puedes desconectar el cable USB."
        return False, res.stderr.strip() or "No se pudo desmontar el dispositivo."
    except Exception as exc:
        return False, str(exc)
