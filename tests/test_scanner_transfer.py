"""Pruebas unitarias para el escáner y el volcador de DJI Neo Transfer."""

from pathlib import Path
import tempfile
import threading
import unittest

from dji_neo_transfer.config import AppConfig
from dji_neo_transfer.scanner import parse_dji_timestamp, scan_media
from dji_neo_transfer.transfer import transfer_items


class TestScannerAndTransfer(unittest.TestCase):
    def test_scan_and_transfer_grouping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drone = root / "InternalSto"
            dcim = drone / "DCIM" / "DJI_001"
            dcim.mkdir(parents=True)

            mp4 = dcim / "DJI_20261222004036_0109_D.MP4"
            srt = dcim / "DJI_20261222004036_0109_D.SRT"
            m4a = dcim / "DJI_20261222004036_0109_D.m4a"
            jpg = dcim / "DJI_20261222004100_0110_D.JPG"

            mp4.write_bytes(b"video-bytes" * 100)
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nGPS\n", encoding="utf-8")
            m4a.write_bytes(b"audio-bytes" * 20)
            jpg.write_bytes(b"jpg-bytes" * 50)

            dest = root / "Dest"
            items = scan_media(drone, dest)
            self.assertEqual(len(items), 2)

            # Ordenados por fecha descendente: primero JPG (00:41:00), luego MP4 (00:40:36)
            self.assertEqual(items[0].kind, "photo")
            self.assertEqual(items[1].kind, "video")
            self.assertEqual(items[1].srt_path, srt)
            self.assertEqual(items[1].m4a_path, m4a)
            self.assertEqual(parse_dji_timestamp(mp4).strftime("%Y-%m-%d"), "2026-12-22")

            cfg = AppConfig(
                dest_dir=str(dest),
                organize_by_date=True,
                copy_srt=True,
                merge_audio=False,  # probamos copia directa sin ffmpeg en test sintético
                skip_existing=True,
                delete_after_transfer=False,
            )
            res = transfer_items(items, cfg, threading.Event(), lambda _p: None)
            self.assertFalse(res.cancelled)
            self.assertEqual(res.transferred_count, 2)
            self.assertEqual(res.failed_items, [])

            day_dir = dest / "2026-12-22"
            self.assertTrue((day_dir / mp4.name).is_file())
            self.assertTrue((day_dir / srt.name).is_file())
            self.assertTrue((day_dir / m4a.name).is_file())
            self.assertTrue((day_dir / jpg.name).is_file())

            # Segundo escaneo debe marcar ambos como ya volcados
            items_after = scan_media(drone, dest)
            self.assertTrue(all(it.already_transferred for it in items_after))


if __name__ == "__main__":
    unittest.main()
