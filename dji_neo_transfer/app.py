"""Interfaz gráfica GTK4 / libadwaita para DJI Neo Transfer."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import threading
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .config import AppConfig, load_config, save_config
from .scanner import DeviceInfo, MediaItem, format_bytes, find_dji_neo_mount, scan_media
from .thumbnails import format_duration, get_or_create_thumbnail, probe_duration
from .transfer import (
    TransferProgress,
    TransferResult,
    delete_items_from_drone,
    eject_device,
    transfer_items,
)

APP_CSS = """
.thumb-frame {
    border-radius: 8px;
    background-color: alpha(@window_fg_color, 0.08);
}
.badge {
    font-size: 0.75em;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
}
.badge-video {
    background-color: alpha(#3584e4, 0.18);
    color: #3584e4;
}
.badge-photo {
    background-color: alpha(#9141ac, 0.18);
    color: #9141ac;
}
.badge-audio {
    background-color: alpha(#e66100, 0.18);
    color: #e66100;
}
.badge-srt {
    background-color: alpha(@window_fg_color, 0.12);
    color: alpha(@window_fg_color, 0.8);
}
.badge-done {
    background-color: alpha(#2ec27e, 0.2);
    color: #26a269;
}
.card-box {
    background-color: @card_bg_color;
    border-radius: 12px;
    padding: 12px;
    border: 1px solid alpha(@window_fg_color, 0.08);
}
"""


class MediaRow(Gtk.ListBoxRow):
    """Fila de la lista para un archivo multimedia del DJI Neo."""

    def __init__(self, item: MediaItem, on_toggle_cb, on_open_cb) -> None:
        super().__init__()
        self.item = item
        self._on_toggle_cb = on_toggle_cb
        self._updating_check = False

        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        outer.set_margin_top(8)
        outer.set_margin_bottom(8)
        outer.set_margin_start(12)
        outer.set_margin_end(12)

        self.check = Gtk.CheckButton()
        self.check.set_active(item.selected)
        self.check.set_valign(Gtk.Align.CENTER)
        self.check.connect("toggled", self._on_check_toggled)
        outer.append(self.check)

        # Miniatura
        thumb_box = Gtk.Box()
        thumb_box.set_size_request(96, 54)
        thumb_box.add_css_class("thumb-frame")
        thumb_box.set_overflow(Gtk.Overflow.HIDDEN)
        thumb_box.set_valign(Gtk.Align.CENTER)

        self.picture = Gtk.Picture()
        self.picture.set_size_request(96, 54)
        self.picture.set_content_fit(Gtk.ContentFit.COVER)
        thumb_box.append(self.picture)
        outer.append(thumb_box)

        # Información principal
        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        info_box.set_hexpand(True)
        info_box.set_valign(Gtk.Align.CENTER)

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name_label = Gtk.Label(label=item.primary_path.name)
        name_label.set_xalign(0)
        name_label.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
        name_label.add_css_class("heading")
        title_row.append(name_label)

        if item.kind == "video":
            title_row.append(self._make_badge("Vídeo", "badge-video"))
        else:
            title_row.append(self._make_badge("Foto", "badge-photo"))

        if item.has_audio:
            title_row.append(self._make_badge("+Audio", "badge-audio"))
        if item.has_srt:
            title_row.append(self._make_badge("+SRT", "badge-srt"))

        self.done_badge = self._make_badge("Ya volcado", "badge-done")
        self.done_badge.set_visible(item.already_transferred)
        title_row.append(self.done_badge)

        info_box.append(title_row)

        self.meta_label = Gtk.Label(label=self._format_meta())
        self.meta_label.set_xalign(0)
        self.meta_label.add_css_class("dim-label")
        self.meta_label.add_css_class("caption")
        info_box.append(self.meta_label)

        outer.append(info_box)

        # Botón abrir/reproducir
        open_btn = Gtk.Button(icon_name="media-playback-start-symbolic" if item.kind == "video" else "image-x-generic-symbolic")
        open_btn.set_tooltip_text("Abrir con el reproductor del sistema")
        open_btn.set_valign(Gtk.Align.CENTER)
        open_btn.add_css_class("flat")
        open_btn.connect("clicked", lambda *_: on_open_cb(self.item))
        outer.append(open_btn)

        self.set_child(outer)

    @staticmethod
    def _make_badge(text: str, css_class: str) -> Gtk.Label:
        lbl = Gtk.Label(label=text)
        lbl.add_css_class("badge")
        lbl.add_css_class(css_class)
        lbl.set_valign(Gtk.Align.CENTER)
        return lbl

    def _format_meta(self) -> str:
        parts = [self.item.display_date, format_bytes(self.item.total_size_bytes)]
        if self.item.duration_sec is not None:
            parts.append(format_duration(self.item.duration_sec))
        return "  •  ".join(parts)

    def _on_check_toggled(self, btn: Gtk.CheckButton) -> None:
        if self._updating_check:
            return
        self.item.selected = btn.get_active()
        self._on_toggle_cb()

    def sync_from_item(self) -> None:
        self._updating_check = True
        self.check.set_active(self.item.selected)
        self.done_badge.set_visible(self.item.already_transferred)
        self.meta_label.set_text(self._format_meta())
        self._updating_check = False

    def set_thumbnail(self, thumb_path: Path) -> None:
        self.picture.set_file(Gio.File.new_for_path(str(thumb_path)))

    def refresh_meta(self) -> None:
        self.meta_label.set_text(self._format_meta())


class DjiNeoWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app)
        self.set_title("DJI Neo Transfer")
        self.set_default_size(920, 680)

        self.config: AppConfig = load_config()
        self.device: Optional[DeviceInfo] = None
        self.manual_source: Optional[Path] = None
        self.items: list[MediaItem] = []
        self.rows: list[MediaRow] = []
        self.current_filter = "all"
        self.is_transferring = False
        self.cancel_event = threading.Event()
        self.thumb_pool = ThreadPoolExecutor(max_workers=3)

        self._build_ui()
        self._scan_device()
        GLib.timeout_add_seconds(3, self._auto_poll_device)

    def _build_ui(self) -> None:
        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.toast_overlay.set_child(root)

        # HeaderBar
        header = Adw.HeaderBar()
        self.title_widget = Adw.WindowTitle(
            title="DJI Neo Transfer",
            subtitle="Buscando dron...",
        )
        header.set_title_widget(self.title_widget)

        refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Actualizar lista de archivos")
        refresh_btn.connect("clicked", lambda *_: self._scan_device())
        header.pack_start(refresh_btn)

        open_dest_btn = Gtk.Button(icon_name="folder-open-symbolic")
        open_dest_btn.set_tooltip_text("Abrir carpeta de destino")
        open_dest_btn.connect("clicked", self._on_open_dest)
        header.pack_start(open_dest_btn)

        self.eject_btn = Gtk.Button(icon_name="media-eject-symbolic")
        self.eject_btn.set_tooltip_text("Expulsar DJI Neo de forma segura")
        self.eject_btn.set_sensitive(False)
        self.eject_btn.connect("clicked", self._on_eject)
        header.pack_end(self.eject_btn)

        root.append(header)

        # Stack principal: página vacía (sin dron) vs contenido principal
        self.main_stack = Gtk.Stack()
        self.main_stack.set_vexpand(True)
        root.append(self.main_stack)

        # 1. Página sin dispositivo
        self.empty_page = Adw.StatusPage()
        self.empty_page.set_icon_name("drive-removable-media-symbolic")
        self.empty_page.set_title("Conecta tu DJI Neo por USB")
        self.empty_page.set_description(
            "Enciende el dron o conéctalo al PC con el cable USB.\n"
            "Cuando aparezca como almacenamiento interno (InternalSto), se cargará automáticamente."
        )
        empty_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        empty_actions.set_halign(Gtk.Align.CENTER)

        retry_btn = Gtk.Button(label="Buscar de nuevo")
        retry_btn.add_css_class("suggested-action")
        retry_btn.add_css_class("pill")
        retry_btn.connect("clicked", lambda *_: self._scan_device())
        empty_actions.append(retry_btn)

        manual_btn = Gtk.Button(label="Elegir carpeta manual...")
        manual_btn.add_css_class("pill")
        manual_btn.connect("clicked", self._on_pick_manual_source)
        empty_actions.append(manual_btn)

        self.empty_page.set_child(empty_actions)
        self.main_stack.add_named(self.empty_page, "empty")

        # 2. Página de contenido
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(14)
        content.set_margin_end(14)

        # Tarjeta de configuración de volcado
        cfg_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cfg_box.add_css_class("card-box")

        dest_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        dest_icon = Gtk.Image.new_from_icon_name("folder-videos-symbolic")
        dest_row.append(dest_icon)

        dest_title = Gtk.Label(label="Destino:")
        dest_title.add_css_class("heading")
        dest_row.append(dest_title)

        self.dest_label = Gtk.Label(label=self.config.dest_dir)
        self.dest_label.set_xalign(0)
        self.dest_label.set_hexpand(True)
        self.dest_label.set_ellipsize(2)  # MIDDLE
        self.dest_label.add_css_class("dim-label")
        dest_row.append(self.dest_label)

        change_dest_btn = Gtk.Button(label="Cambiar...")
        change_dest_btn.connect("clicked", self._on_pick_dest)
        dest_row.append(change_dest_btn)
        cfg_box.append(dest_row)

        # Opciones en FlowBox
        opts_flow = Gtk.FlowBox()
        opts_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        opts_flow.set_row_spacing(4)
        opts_flow.set_column_spacing(14)
        opts_flow.set_min_children_per_line(2)
        opts_flow.set_max_children_per_line(5)

        self.chk_date = self._make_option_check(
            "Organizar por fecha (AAAA-MM-DD)", self.config.organize_by_date, "organize_by_date"
        )
        self.chk_audio = self._make_option_check(
            "Fusionar audio (.m4a) en vídeo", self.config.merge_audio, "merge_audio"
        )
        self.chk_srt = self._make_option_check(
            "Copiar telemetría (.SRT)", self.config.copy_srt, "copy_srt"
        )
        self.chk_skip = self._make_option_check(
            "Omitir ya volcados", self.config.skip_existing, "skip_existing"
        )
        self.chk_delete = self._make_option_check(
            "Borrar del dron tras volcar", self.config.delete_after_transfer, "delete_after_transfer"
        )
        for chk in (self.chk_date, self.chk_audio, self.chk_srt, self.chk_skip, self.chk_delete):
            opts_flow.append(chk)

        cfg_box.append(opts_flow)
        content.append(cfg_box)

        # Barra de filtros y selección
        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        filter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        filter_box.add_css_class("linked")
        self.filter_buttons: dict[str, Gtk.ToggleButton] = {}
        first_btn: Optional[Gtk.ToggleButton] = None
        for key, label in (("all", "Todos"), ("pending", "Pendientes"), ("video", "Vídeos"), ("photo", "Fotos")):
            btn = Gtk.ToggleButton(label=label)
            if first_btn is None:
                btn.set_active(True)
                first_btn = btn
            else:
                btn.set_group(first_btn)
            btn.connect("toggled", self._on_filter_changed, key)
            filter_box.append(btn)
            self.filter_buttons[key] = btn
        toolbar.append(filter_box)

        sel_pending_btn = Gtk.Button(label="Sel. pendientes")
        sel_pending_btn.connect("clicked", lambda *_: self._select_mode("pending"))
        toolbar.append(sel_pending_btn)

        sel_all_btn = Gtk.Button(label="Todos")
        sel_all_btn.connect("clicked", lambda *_: self._select_mode("all"))
        toolbar.append(sel_all_btn)

        sel_none_btn = Gtk.Button(label="Ninguno")
        sel_none_btn.connect("clicked", lambda *_: self._select_mode("none"))
        toolbar.append(sel_none_btn)

        self.summary_label = Gtk.Label(label="")
        self.summary_label.set_hexpand(True)
        self.summary_label.set_xalign(1)
        self.summary_label.add_css_class("dim-label")
        toolbar.append(self.summary_label)

        content.append(toolbar)

        # Lista de archivos
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.add_css_class("card")

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.set_filter_func(self._filter_row)
        self.listbox.connect("row-activated", self._on_row_activated)
        scrolled.set_child(self.listbox)
        content.append(scrolled)

        # Barra inferior de progreso y acciones
        bottom_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        self.progress_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.progress_box.set_visible(False)

        prog_left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        prog_left.set_hexpand(True)
        self.progress_label = Gtk.Label(label="")
        self.progress_label.set_xalign(0)
        self.progress_label.set_ellipsize(3)
        self.progress_bar = Gtk.ProgressBar()
        prog_left.append(self.progress_label)
        prog_left.append(self.progress_bar)
        self.progress_box.append(prog_left)

        self.cancel_btn = Gtk.Button(label="Cancelar")
        self.cancel_btn.connect("clicked", lambda *_: self.cancel_event.set())
        self.progress_box.append(self.cancel_btn)
        bottom_box.append(self.progress_box)

        actions_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.delete_btn = Gtk.Button(label="Borrar seleccionados del dron")
        self.delete_btn.add_css_class("destructive-action")
        self.delete_btn.connect("clicked", self._on_delete_selected)
        actions_row.append(self.delete_btn)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        actions_row.append(spacer)

        self.transfer_btn = Gtk.Button(label="Volcar seleccionados al PC")
        self.transfer_btn.add_css_class("suggested-action")
        self.transfer_btn.add_css_class("pill")
        self.transfer_btn.connect("clicked", self._on_start_transfer)
        actions_row.append(self.transfer_btn)

        bottom_box.append(actions_row)
        content.append(bottom_box)

        self.main_stack.add_named(content, "content")

    def _make_option_check(self, label: str, initial: bool, attr_name: str) -> Gtk.CheckButton:
        chk = Gtk.CheckButton(label=label)
        chk.set_active(initial)
        chk.connect("toggled", self._on_option_toggled, attr_name)
        return chk

    def _on_option_toggled(self, chk: Gtk.CheckButton, attr_name: str) -> None:
        setattr(self.config, attr_name, chk.get_active())
        save_config(self.config)

    def _show_toast(self, message: str) -> None:
        self.toast_overlay.add_toast(Adw.Toast.new(message))

    def _auto_poll_device(self) -> bool:
        if self.is_transferring:
            return True
        if self.device is None and self.manual_source is None:
            found = find_dji_neo_mount()
            if found is not None:
                self._scan_device()
        elif self.device is not None and not self.device.mount_path.exists():
            self.device = None
            self._scan_device()
        return True

    def _scan_device(self) -> None:
        if self.manual_source and self.manual_source.exists():
            source_path = self.manual_source
            self.device = None
            self.title_widget.set_subtitle(f"Carpeta: {source_path}")
            self.eject_btn.set_sensitive(False)
        else:
            self.device = find_dji_neo_mount()
            if self.device is None:
                self.title_widget.set_subtitle("Sin DJI Neo conectado")
                self.eject_btn.set_sensitive(False)
                self.main_stack.set_visible_child_name("empty")
                return
            source_path = self.device.mount_path
            self.title_widget.set_subtitle(
                f"{self.device.name}  •  {format_bytes(self.device.free_bytes)} libres de {format_bytes(self.device.total_bytes)}"
            )
            self.eject_btn.set_sensitive(True)

        self.main_stack.set_visible_child_name("content")
        dest_dir = Path(self.config.dest_dir)
        self.items = scan_media(source_path, dest_dir)
        self._rebuild_list()

    def _rebuild_list(self) -> None:
        while True:
            child = self.listbox.get_first_child()
            if child is None:
                break
            self.listbox.remove(child)
        self.rows.clear()

        for item in self.items:
            row = MediaRow(item, self._update_summary, self._open_media)
            self.rows.append(row)
            self.listbox.append(row)
            self._schedule_thumb_and_meta(row)

        self.listbox.invalidate_filter()
        self._update_summary()

    def _schedule_thumb_and_meta(self, row: MediaRow) -> None:
        item = row.item

        def _worker() -> None:
            thumb = get_or_create_thumbnail(item.primary_path, item.kind)
            if item.kind == "video" and item.duration_sec is None:
                item.duration_sec = probe_duration(item.primary_path)

            def _apply() -> bool:
                if thumb is not None:
                    row.set_thumbnail(thumb)
                row.refresh_meta()
                return False

            GLib.idle_add(_apply)

        self.thumb_pool.submit(_worker)

    def _filter_row(self, row: MediaRow) -> bool:
        item = row.item
        if self.current_filter == "pending":
            return not item.already_transferred
        if self.current_filter == "video":
            return item.kind == "video"
        if self.current_filter == "photo":
            return item.kind == "photo"
        return True

    def _on_filter_changed(self, btn: Gtk.ToggleButton, key: str) -> None:
        if btn.get_active():
            self.current_filter = key
            self.listbox.invalidate_filter()

    def _select_mode(self, mode: str) -> None:
        for row in self.rows:
            if not self._filter_row(row):
                continue
            if mode == "all":
                row.item.selected = True
            elif mode == "none":
                row.item.selected = False
            elif mode == "pending":
                row.item.selected = not row.item.already_transferred
            row.sync_from_item()
        self._update_summary()

    def _update_summary(self) -> None:
        selected = [it for it in self.items if it.selected]
        total_size = sum(it.total_size_bytes for it in selected)
        pending_count = sum(1 for it in self.items if not it.already_transferred)
        self.summary_label.set_text(
            f"{len(selected)} seleccionados ({format_bytes(total_size)})  •  {pending_count} pendientes de {len(self.items)}"
        )
        can_act = len(selected) > 0 and not self.is_transferring
        self.transfer_btn.set_sensitive(can_act)
        self.delete_btn.set_sensitive(can_act)

    def _on_row_activated(self, _listbox: Gtk.ListBox, row: MediaRow) -> None:
        row.item.selected = not row.item.selected
        row.sync_from_item()
        self._update_summary()

    def _open_media(self, item: MediaItem) -> None:
        subprocess.Popen(["xdg-open", str(item.primary_path)])

    def _on_open_dest(self, *_args) -> None:
        dest = Path(self.config.dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(dest)])

    def _on_pick_dest(self, *_args) -> None:
        dialog = Gtk.FileDialog(title="Elegir carpeta de destino")
        initial = Path(self.config.dest_dir)
        if initial.exists():
            dialog.set_initial_folder(Gio.File.new_for_path(str(initial)))

        def _done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                folder = dlg.select_folder_finish(res)
                if folder:
                    self.config.dest_dir = folder.get_path()
                    save_config(self.config)
                    self.dest_label.set_text(self.config.dest_dir)
                    self._scan_device()
            except GLib.Error:
                pass

        dialog.select_folder(self, None, _done)

    def _on_pick_manual_source(self, *_args) -> None:
        dialog = Gtk.FileDialog(title="Elegir carpeta del DJI Neo (ej. InternalSto)")

        def _done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                folder = dlg.select_folder_finish(res)
                if folder:
                    self.manual_source = Path(folder.get_path())
                    self._scan_device()
            except GLib.Error:
                pass

        dialog.select_folder(self, None, _done)

    def _set_transferring(self, active: bool) -> None:
        self.is_transferring = active
        self.progress_box.set_visible(active)
        self.transfer_btn.set_sensitive(not active)
        self.delete_btn.set_sensitive(not active)
        self.eject_btn.set_sensitive(not active and self.device is not None)

    def _on_start_transfer(self, *_args) -> None:
        selected = [it for it in self.items if it.selected]
        if not selected:
            return

        self.cancel_event.clear()
        self._set_transferring(True)
        self.progress_bar.set_fraction(0.0)
        self.progress_label.set_text("Iniciando volcado...")

        def _on_progress(prog: TransferProgress) -> None:
            def _ui() -> bool:
                frac = prog.bytes_copied / prog.total_bytes if prog.total_bytes > 0 else 0.0
                self.progress_bar.set_fraction(min(1.0, max(0.0, frac)))
                self.progress_label.set_text(f"[{prog.current_index}/{prog.total_items}] {prog.status_text}")
                return False

            GLib.idle_add(_ui)

        def _worker() -> None:
            result: TransferResult = transfer_items(selected, self.config, self.cancel_event, _on_progress)

            def _finish() -> bool:
                self._set_transferring(False)
                if self.config.delete_after_transfer and result.transferred_count > 0:
                    self._scan_device()
                else:
                    for row in self.rows:
                        row.sync_from_item()
                    self._update_summary()

                if result.cancelled:
                    self._show_toast("Volcado cancelado.")
                elif result.failed_items:
                    self._show_toast(
                        f"Volcados {result.transferred_count}, errores en {len(result.failed_items)} archivo(s)."
                    )
                else:
                    self._show_toast(
                        f"¡Volcado completado! {result.transferred_count} copiado(s), {result.skipped_count} omitido(s)."
                    )
                return False

            GLib.idle_add(_finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_delete_selected(self, *_args) -> None:
        selected = [it for it in self.items if it.selected]
        if not selected:
            return

        dialog = Adw.AlertDialog(
            heading="¿Borrar archivos del DJI Neo?",
            body=f"Se eliminarán permanentemente {len(selected)} elemento(s) (y sus .SRT/.m4a asociados) de la memoria del dron.",
        )
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("delete", "Borrar del dron")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def _on_response(dlg: Adw.AlertDialog, response: str) -> None:
            if response != "delete":
                return
            deleted, errors = delete_items_from_drone(selected)
            self._scan_device()
            if errors:
                self._show_toast(f"Borrados {deleted}, con {len(errors)} error(es).")
            else:
                self._show_toast(f"Eliminados {deleted} elemento(s) del DJI Neo.")

        dialog.connect("response", _on_response)
        dialog.present(self)

    def _on_eject(self, *_args) -> None:
        if self.device is None:
            return
        ok, msg = eject_device(self.device.mount_path)
        self._show_toast(msg)
        if ok:
            self.device = None
            self._scan_device()


class DjiNeoApp(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id="io.github.djineo.Transfer")

    def do_activate(self) -> None:
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(APP_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
        win = self.props.active_window
        if not win:
            win = DjiNeoWindow(self)
        win.present()


def main() -> int:
    app = DjiNeoApp()
    return app.run(None)
