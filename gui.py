"""
Graphical user interface for the Bunkr Downloader.
"""
#import asyncio
import io
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import threading
import webbrowser
from tkinter import filedialog

import customtkinter as ctk

from src import gui_theme as theme
from src.config import DOWNLOAD_FOLDER, MAX_RETRIES, MAX_WORKERS
from src.version import __version__ as BACKEND_VERSION

GUI_VERSION = "2026.12.11"
GITHUB_URL = "https://github.com/ZeroHackz/BunkrDownloader"

# When running from a PyInstaller bundle, sys.executable is the GUI's own .exe
# and there's no separate python.exe to invoke. Instead we self-exec with the
# `--gui-runner` sentinel to enter runner mode (see __main__ at the bottom).
IS_FROZEN = getattr(sys, "frozen", False)


def _child_python_exe():
    """Prefer pythonw.exe so the child has no console window. Only used when
    running from source, and never returns the bundled .exe."""
    exe = sys.executable
    base = os.path.dirname(exe)
    candidate = os.path.join(base, "pythonw.exe")
    if os.path.isfile(candidate):
        return candidate
    return exe

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

PAD = theme.LG
CARD_PAD = theme.LG
CARD_INSET = theme.SM          # tighter padding for dense cards
FIELD_LABEL_W = 118            # keeps paired fields starting at the same x
FIELD_BTN_W = 84               # so Paste / Browse button pairs line up


def _card(parent, **kw):
    """White utility card: 18px radius, 1px hairline, no shadow."""
    opts = dict(fg_color=theme.CANVAS, corner_radius=theme.R_LG,
                border_width=1, border_color=theme.HAIRLINE)
    opts.update(kw)
    return ctk.CTkFrame(parent, **opts)


def _label(parent, text, *, size=None, weight="normal", color=None, **kw):
    return ctk.CTkLabel(parent, text=text,
                        text_color=color or theme.INK_MUTED_48,
                        font=theme.text(size or theme.F_CAPTION, weight), **kw)


def _section(parent, text):
    """Small card heading, like the Source / Output labels."""
    return _label(parent, text, weight="bold", color=theme.INK_MUTED_80)


def _entry(parent, **kw):
    opts = dict(height=theme.CONTROL_H, corner_radius=theme.R_MD, border_width=1,
                border_color=theme.HAIRLINE, fg_color=theme.CANVAS,
                text_color=theme.INK, placeholder_text_color=theme.INK_MUTED_48,
                font=theme.text(theme.F_BODY))
    opts.update(kw)
    return ctk.CTkEntry(parent, **opts)


def _ghost_button(parent, text, command, *, width=90, danger=False, warning=False):
    """Outlined pill, the secondary action grammar."""
    if danger:
        accent = theme.DANGER
    elif warning:
        accent = theme.WARNING
    else:
        accent = theme.PRIMARY
    return ctk.CTkButton(
        parent, text=text, command=command, width=width,
        height=theme.CONTROL_H, corner_radius=theme.R_PILL,
        fg_color=theme.CANVAS, hover_color=theme.CANVAS_PARCHMENT,
        text_color=accent, border_width=1, border_color=accent,
        font=theme.text(theme.F_BODY))


def _primary_button(parent, text, command, *, width=140):
    """Filled green pill: the go action in the green/amber/red set."""
    return ctk.CTkButton(
        parent, text=text, command=command, width=width,
        height=theme.PRIMARY_H, corner_radius=theme.R_PILL,
        fg_color=theme.SUCCESS, hover_color=theme.SUCCESS_HOVER,
        text_color=theme.BODY_ON_ACCENT,
        font=theme.text(theme.F_BODY, "bold"))


def resource_path(relative_path):
    """Get absolute path to resource, works for dev and for PyInstaller."""
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


SETTINGS_FILE = "settings.json"

DEFAULT_SETTINGS = {
    "download_folder": "",
    "max_workers": MAX_WORKERS,
    "max_retries": MAX_RETRIES,
    "include": "",
    "exclude": "",
    "no_disk_check": False,
    "no_download_folder": False,
    "external_console": False,
    "disable_server_check": False,
    "theme": "dark",
}


def _clamp_int(value, low, high, default):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def settings_path():
    if os.environ.get("APPIMAGE"):
        # Inside an AppImage sys.executable lives on a read-only mount; keep
        # settings next to the .AppImage file instead (portable, like the .exe).
        base = os.path.dirname(os.environ["APPIMAGE"])
    elif IS_FROZEN:
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(sys.argv[0])) if sys.argv and sys.argv[0] else os.path.abspath(".")
    return os.path.join(base, SETTINGS_FILE)


def load_settings():
    path = settings_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                merged = dict(DEFAULT_SETTINGS)
                for key in DEFAULT_SETTINGS:
                    if key in data:
                        merged[key] = data[key]
                return merged
        except (OSError, ValueError, TypeError):
            pass
    return dict(DEFAULT_SETTINGS)


def save_settings(settings):
    path = settings_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
    except OSError:
        pass


def _open_in_file_manager(path):
    """Open `path` in the OS file manager. No-op if the path doesn't exist."""
    if not os.path.isdir(path):
        return
    system = platform.system()
    if system == "Windows":
        os.startfile(path)  # noqa: S606
    elif system == "Darwin":
        subprocess.run(["open", path], check=False)
    else:
        subprocess.run(["xdg-open", path], check=False)


def _find_terminal_emulator():
    """Return an argv prefix that opens a new terminal window running a command,
    or None if no supported terminal emulator is found on this system (Linux/macOS)."""
    for term, run_flag in (
        ("x-terminal-emulator", "-e"),
        ("gnome-terminal", "--"),
        ("konsole", "-e"),
        ("xfce4-terminal", "-e"),
        ("xterm", "-e"),
    ):
        if shutil.which(term):
            return [term, run_flag]
    return None


class IORedirector(io.StringIO):
    """Thread-safe stdout redirector that writes to a CTkTextbox via after()."""

    def __init__(self, textbox, root):
        super().__init__()
        self.textbox = textbox
        self.root = root

    def _classify(self, text):
        """Map backend log lines to a color tag based on keywords."""
        lower = text.lower()
        if "download failed" in lower or "error" in lower or "exceeded" in lower:
            return "fail"
        if "skipped" in lower or "already been downloaded" in lower:
            return "skip"
        if "completed" in lower or "success" in lower:
            return "ok"
        return None

    def write(self, text):
        tag = self._classify(text)

        def _append():
            self.textbox.configure(state="normal")
            if tag:
                self.textbox.insert("end", text, tag)
            else:
                self.textbox.insert("end", text)
            self.textbox.see("end")
            self.textbox.configure(state="disabled")
        self.root.after(0, _append)

    def flush(self):
        pass


class DownloaderUI(ctk.CTk):
    """Main application window for the Bunkr Downloader."""

    def __init__(self):
        super().__init__()

        self.title(f"Bunkr Downloader v{GUI_VERSION}")
        self.geometry("780x740")
        self.minsize(680, 660)
        self._stop_requested = False      # Pause: skip remaining URLs after current
        self._force_stop = False          # Stop: hard-kill current download
        self._worker_thread = None        # Worker thread running _run_batch
        self._active_proc = None          # External console subprocess (if used)
        self._album_total = 0             # Files in the currently downloading album
        self._album_done = 0              # Files finished so far in the album
        self._active_files = []           # Filenames currently downloading
        self._active_lock = threading.Lock()
        self._url_index = 0               # 1-based URL index in the current batch
        self._url_total = 0               # Total URLs in the current batch

        self.after(200, self._set_window_icon)

        # Load settings first: the saved theme has to be applied before any
        # widget exists, or every (light, dark) colour pair resolves wrong.
        self._settings = load_settings()
        ctk.set_appearance_mode(self._settings.get("theme", "dark"))
        self._settings["max_workers"] = _clamp_int(self._settings["max_workers"], 1, 5, MAX_WORKERS)
        self._settings["max_retries"] = _clamp_int(self._settings["max_retries"], 1, 10, MAX_RETRIES)
        self.dest_var = ctk.StringVar(value=self._settings["download_folder"])

        self.configure(fg_color=theme.CANVAS_PARCHMENT)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Shared StringVar for download destination (Download tab + Settings tab stay in sync).
        # Left blank by default so the backend uses its own './Downloads/'. Pre-filling
        # this with "Downloads" would pass --custom-path Downloads, and the backend
        # would create Downloads/Downloads/<album>/.

        # ── Header ───────────────────────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, theme.SM))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(header, text="Bunkr Downloader", text_color=theme.INK,
                     font=theme.display(theme.F_HERO)).grid(row=0, column=0, sticky="w")
        _label(header, f"Version {GUI_VERSION}").grid(
            row=0, column=1, sticky="e", padx=(0, theme.SM))

        self.theme_btn = ctk.CTkButton(
            header, text=self._theme_glyph(),
            width=theme.ICON_BTN, height=theme.ICON_BTN,
            corner_radius=theme.ICON_BTN // 2, command=self._toggle_theme,
            fg_color="transparent", hover_color=theme.DIVIDER_SOFT,
            text_color=theme.INK, border_width=1, border_color=theme.HAIRLINE,
            font=theme.text(19))
        self.theme_btn.grid(row=0, column=2, sticky="e")

        # ── Tabs, styled as a segmented control ──────────────────────────────
        self.tabs = ctk.CTkTabview(
            self,
            fg_color=theme.CANVAS_PARCHMENT,
            border_width=0,
            corner_radius=theme.R_SM,
            anchor="w",
            segmented_button_fg_color=theme.SEGMENT_TRACK,
            segmented_button_selected_color=theme.SEGMENT_THUMB,
            segmented_button_selected_hover_color=theme.SEGMENT_THUMB,
            segmented_button_unselected_color=theme.SEGMENT_TRACK,
            segmented_button_unselected_hover_color=theme.DIVIDER_SOFT,
            text_color=theme.INK,
        )
        self.tabs.grid(row=1, column=0, padx=PAD, pady=(0, theme.SM), sticky="nsew")

        self.tab_dl = self.tabs.add("Download")
        self.tab_settings = self.tabs.add("Settings")
        self.tab_about = self.tabs.add("About")

        self._build_download_tab()
        self._build_settings_tab()
        self._build_about_tab()

        # Must call after tabs are built (accesses self.mode)
        self._toggle_mode()

        # ── Status bar ───────────────────────────────────────────────────────
        self.status_var = ctk.StringVar(value="Ready")
        ctk.CTkLabel(self, textvariable=self.status_var, anchor="w",
                     text_color=theme.INK_MUTED_48,
                     font=theme.text(theme.F_CAPTION)).grid(
            row=2, column=0, padx=PAD + theme.XXS, pady=(0, theme.SM), sticky="ew")

        # Redirect stdout so downloader print() output flows into the log
        sys.stdout = IORedirector(self.log, self)

        # Route Python logging to the same textbox. The backend's log_manager calls
        # logging.info(...) when --disable-ui is on; without a handler, those messages
        # are silently swallowed and the GUI looks frozen during long downloads.
        gui_handler = logging.StreamHandler(sys.stdout)
        gui_handler.setFormatter(logging.Formatter("%(message)s"))
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(gui_handler)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ─────────────────────────────────────────────────────────────────────────
    # Tab builders
    # ─────────────────────────────────────────────────────────────────────────

    def _build_download_tab(self):
        tab = self.tab_dl
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(4, weight=1)

        # Mode selector
        mode_card = _card(tab)
        mode_card.grid(row=0, column=0, padx=0, pady=(0, theme.XS), sticky="ew")
        _section(mode_card, "Download mode").pack(
            side="left", padx=(CARD_INSET, theme.SM), pady=theme.XS)
        self.mode = ctk.StringVar(value="url")
        for text, value in (("Single URL", "url"), ("Batch from file", "file")):
            ctk.CTkRadioButton(
                mode_card, text=text, variable=self.mode, value=value,
                command=self._toggle_mode,
                fg_color=theme.PRIMARY_SOLID, hover_color=theme.PRIMARY_HOVER,
                border_color=theme.INK_MUTED_48, text_color=theme.INK,
                radiobutton_width=16, radiobutton_height=16,
                font=theme.text(theme.F_BODY)).pack(
                side="left", padx=(0, theme.MD), pady=theme.XS)

        # Source and destination share one card, so both fields come out the same
        # width and both buttons line up on the right edge.
        src_card = _card(tab)
        src_card.grid(row=1, column=0, padx=0, pady=(0, theme.SM), sticky="ew")
        src_card.grid_columnconfigure(0, weight=1)

        def make_row(r, label, *, button_text, command, placeholder="",
                     textvariable=None, danger=False, top=False, bottom=False):
            """One label + field + button row. The widgets are children of the row
            frame: gridding a child of the card into the row would drop it into
            the card's own grid instead."""
            row = ctk.CTkFrame(src_card, fg_color="transparent")
            row.grid(row=r, column=0, sticky="ew", padx=CARD_INSET,
                     pady=((CARD_INSET if top else theme.XXS),
                           (CARD_INSET if bottom else theme.XXS)))
            row.grid_columnconfigure(1, weight=1)
            _label(row, label, size=theme.F_BODY, color=theme.INK,
                   width=FIELD_LABEL_W, anchor="w").grid(
                row=0, column=0, padx=(0, theme.SM))
            entry = _entry(row, placeholder_text=placeholder,
                           textvariable=textvariable)
            entry.grid(row=0, column=1, sticky="ew")
            _ghost_button(row, button_text, command, width=FIELD_BTN_W,
                          danger=danger).grid(row=0, column=2, padx=(theme.XS, 0))
            return row, entry

        self.url_frame, self.url_entry = make_row(
            0, "Bunkr URL",
            placeholder="Paste a Bunkr album or file URL here…",
            button_text="Paste", command=self._paste_url, danger=True, top=True)

        self.file_frame, self.file_entry = make_row(
            0, "URL list file",
            placeholder="Click Browse to select a .txt file…",
            button_text="Browse", command=self._browse_input_file, top=True)

        self.dest_row, _ = make_row(
            1, "Save downloads to",
            textvariable=self.dest_var,
            button_text="Browse", command=self._browse_dest_dir)

        # This field is bound to a StringVar, and Tk suppresses placeholders for
        # bound entries, so the default is stated here instead.
        _label(src_card,
               f"Leave blank to save into ./{DOWNLOAD_FOLDER}/ next to the app.",
               size=theme.F_FINE).grid(
            row=2, column=0, sticky="w", padx=CARD_INSET,
            pady=(0, CARD_INSET))

        # Action buttons
        btn_frame = ctk.CTkFrame(tab, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=0, pady=(0, theme.SM), sticky="ew")
        self.run_btn = _primary_button(btn_frame, "Download", self._start_download,
                                       width=150)
        self.run_btn.pack(side="left")
        self.pause_btn = _ghost_button(btn_frame, "Pause", self._pause, width=100,
                                       warning=True)
        self.pause_btn.configure(state="disabled")
        self.pause_btn.pack(side="left", padx=(theme.XS, 0))
        self.stop_btn = _ghost_button(btn_frame, "Stop", self._stop, width=100,
                                      danger=True)
        self.stop_btn.configure(state="disabled")
        self.stop_btn.pack(side="left", padx=(theme.XS, 0))
        self.open_btn = _ghost_button(btn_frame, "Open folder", self._open_dest,
                                      width=130)
        self.open_btn.configure(text_color=theme.INK, border_color=theme.HAIRLINE)
        self.open_btn.pack(side="right")

        # Progress bar (switched to indeterminate while a download runs). Idle it
        # is the same colour as its track, so no stray dot shows before a run.
        self.progress = ctk.CTkProgressBar(
            tab, mode="determinate", height=6, corner_radius=theme.R_PILL,
            fg_color=theme.DIVIDER_SOFT, progress_color=theme.DIVIDER_SOFT)
        self.progress.grid(row=3, column=0, padx=0, pady=(0, theme.SM), sticky="ew")
        self.progress.set(0)

        # Log card
        log_card = _card(tab)
        log_card.grid(row=4, column=0, padx=0, pady=0, sticky="nsew")
        log_card.grid_columnconfigure(0, weight=1)
        log_card.grid_rowconfigure(1, weight=1)
        _section(log_card, "Activity").grid(
            row=0, column=0, sticky="w", padx=CARD_INSET, pady=(theme.SM, theme.XS))

        # Activity is the largest box: it carries the live file list and the
        # backend console output. The height here is only its floor, so the row
        # can shrink on small windows without pushing the status bar off-screen.
        self.log = ctk.CTkTextbox(
            log_card, font=theme.mono(theme.F_FINE),
            fg_color=theme.CANVAS, text_color=theme.INK_MUTED_80,
            corner_radius=theme.R_MD, border_width=0, wrap="word", height=150)
        self.log.grid(row=1, column=0, padx=theme.SM, pady=(0, theme.SM), sticky="nsew")
        self.log.configure(state="disabled")

        # Color tags for the log textbox (plain Tk, so colours must be resolved)
        self._apply_log_tags()

    def _build_settings_tab(self):
        tab = self.tab_settings
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        # Settings are taller than the tab, so keep them scrollable instead of
        # clipping the last card. A fixed height request is important: otherwise
        # the frame asks for its full content height and pushes the status bar
        # out of the window.
        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent",
                                        corner_radius=0, height=320)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        def row_of(card, r, label, widget):
            _label(card, label, size=theme.F_BODY, color=theme.INK).grid(
                row=r, column=0, padx=(CARD_PAD, theme.SM),
                pady=theme.XXS, sticky="w")
            widget.grid(row=r, column=1, padx=(0, CARD_PAD),
                        pady=theme.XXS, sticky="ew")

        def slider_of(card, r, label, attr, value, command, low, high, steps):
            frame = ctk.CTkFrame(card, fg_color="transparent")
            frame.grid_columnconfigure(0, weight=1)
            slider = ctk.CTkSlider(
                frame, from_=low, to=high, number_of_steps=steps,
                command=command, height=18, corner_radius=theme.R_PILL,
                fg_color=theme.DIVIDER_SOFT, progress_color=theme.PRIMARY,
                button_color=theme.CANVAS, button_hover_color=theme.CANVAS_PARCHMENT,
                border_width=2, border_color=theme.HAIRLINE)
            slider.set(value)
            slider.grid(row=0, column=0, sticky="ew")
            number = ctk.CTkLabel(frame, text=str(value), width=24,
                                  text_color=theme.INK, font=theme.text(theme.F_BODY))
            number.grid(row=0, column=1, padx=(theme.XS, 0))
            setattr(self, attr + "_slider", slider)
            setattr(self, attr + "_label", number)
            row_of(card, r, label, frame)

        def checkbox_of(card, r, text, var):
            ctk.CTkCheckBox(
                card, text=text, variable=var,
                fg_color=theme.PRIMARY_SOLID, hover_color=theme.PRIMARY_HOVER,
                border_color=theme.INK_MUTED_48, text_color=theme.INK,
                font=theme.text(theme.F_BODY), checkbox_width=18,
                checkbox_height=18, corner_radius=theme.XXS).grid(
                row=r, column=0, columnspan=2, sticky="w",
                padx=CARD_PAD, pady=theme.XXS)

        # ── Download ─────────────────────────────────────────────────────────
        dl = _card(scroll)
        dl.grid(row=0, column=0, sticky="ew", pady=(0, theme.SM))
        dl.grid_columnconfigure(1, weight=1)

        _section(dl, "Download").grid(
            row=0, column=0, columnspan=2, sticky="w",
            padx=CARD_PAD, pady=(CARD_PAD, theme.XS))

        dest_row = ctk.CTkFrame(dl, fg_color="transparent")
        dest_row.grid_columnconfigure(0, weight=1)
        _entry(dest_row, textvariable=self.dest_var,
               placeholder_text=f"Default: ./{DOWNLOAD_FOLDER}/  (click Browse to change)").grid(
            row=0, column=0, padx=(0, theme.XS), sticky="ew")
        _ghost_button(dest_row, "Browse", self._browse_dest_dir, width=90).grid(
            row=0, column=1)
        row_of(dl, 1, "Default save folder", dest_row)

        slider_of(dl, 2, "Max concurrent downloads", "workers",
                  self._settings["max_workers"], self._on_workers_change, 1, 5, 4)

        _label(dl, "Leave blank to use the folder next to the app.", size=theme.F_FINE).grid(
            row=3, column=0, columnspan=2, sticky="w",
            padx=CARD_PAD, pady=(theme.XS, CARD_PAD))

        # ── File filters ─────────────────────────────────────────────────────
        filt = _card(scroll)
        filt.grid(row=1, column=0, sticky="ew", pady=(0, theme.SM))
        filt.grid_columnconfigure(1, weight=1)

        _section(filt, "File filters").grid(
            row=0, column=0, columnspan=2, sticky="w",
            padx=CARD_PAD, pady=(CARD_PAD, theme.XS))

        self.settings_include = _entry(
            filt, placeholder_text="e.g. mp4 jpg png (leave blank for everything)")
        if self._settings["include"]:
            self.settings_include.insert(0, self._settings["include"])
        row_of(filt, 1, "Include only", self.settings_include)

        self.settings_exclude = _entry(
            filt, placeholder_text="e.g. .thumb preview sample")
        if self._settings["exclude"]:
            self.settings_exclude.insert(0, self._settings["exclude"])
        row_of(filt, 2, "Exclude", self.settings_exclude)

        _label(filt, "Space separated keywords. Leave both blank to download everything.",
               size=theme.F_FINE).grid(
            row=3, column=0, columnspan=2, sticky="w",
            padx=CARD_PAD, pady=(theme.XS, CARD_PAD))

        # ── Advanced ─────────────────────────────────────────────────────────
        adv = _card(scroll)
        adv.grid(row=2, column=0, sticky="ew", pady=(0, theme.SM))
        adv.grid_columnconfigure(1, weight=1)

        _section(adv, "Advanced").grid(
            row=0, column=0, columnspan=2, sticky="w",
            padx=CARD_PAD, pady=(CARD_PAD, theme.XS))

        slider_of(adv, 1, "Max retries per file", "retries",
                  self._settings["max_retries"], self._on_retries_change, 1, 10, 9)

        self.opt_no_disk_check = ctk.BooleanVar(value=self._settings["no_disk_check"])
        checkbox_of(adv, 2, "Skip disk space check before downloading",
                    self.opt_no_disk_check)

        self.opt_disable_server_check = ctk.BooleanVar(
            value=self._settings["disable_server_check"])
        checkbox_of(adv, 3,
                    "Skip server status check (download from offline-marked domains)",
                    self.opt_disable_server_check)

        self.opt_no_dl_folder = ctk.BooleanVar(value=self._settings["no_download_folder"])
        checkbox_of(adv, 4, 'Skip the "Downloads" subfolder when using the default path',
                    self.opt_no_dl_folder)

        self.opt_external_console = ctk.BooleanVar(value=self._settings["external_console"])
        checkbox_of(adv, 5, "Show detailed CLI window during downloads",
                    self.opt_external_console)

        _label(adv, "A custom save folder already skips the Downloads subfolder. "
                    "The CLI window opens a separate console with full progress bars.",
               size=theme.F_FINE).grid(
            row=6, column=0, columnspan=2, sticky="w",
            padx=CARD_PAD, pady=(theme.XS, CARD_PAD))

    def _build_about_tab(self):
        tab = self.tab_about
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        wrap = ctk.CTkFrame(tab, fg_color="transparent")
        wrap.grid(row=0, column=0, sticky="n")
        wrap.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(wrap, text="Bunkr Downloader", text_color=theme.INK,
                     font=theme.display(theme.F_DISPLAY)).grid(
            row=0, column=0, pady=(theme.XXL, theme.XXS))
        _label(wrap, f"GUI {GUI_VERSION}  ·  by ZeroHackz",
               size=theme.F_CAPTION, color=theme.INK_MUTED_48).grid(
            row=1, column=0, pady=(0, theme.XXS))
        _label(wrap, f"Backend {BACKEND_VERSION}",
               size=theme.F_FINE, color=theme.INK_MUTED_48).grid(
            row=2, column=0, pady=(0, theme.LG))

        _label(wrap,
               "A clean GUI for downloading Bunkr albums and files.\n"
               "Supports both single URLs and batch downloads from a text file.",
               size=theme.F_BODY, color=theme.INK_MUTED_80,
               wraplength=430, justify="center").grid(
            row=3, column=0, pady=(0, theme.LG))

        _ghost_button(wrap, "View on GitHub", lambda: webbrowser.open(GITHUB_URL),
                      width=170).grid(row=4, column=0, pady=theme.XS)

        _label(wrap, "MIT License", size=theme.F_FINE).grid(
            row=5, column=0, pady=(theme.LG, 0))

    # ─────────────────────────────────────────────────────────────────────────
    # UI helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _set_window_icon(self):
        """Set the window/taskbar icon. .ico works via iconbitmap on Windows;
        elsewhere (X11/macOS) it needs a PNG passed to iconphoto instead."""
        try:
            if platform.system() == "Windows":
                self.iconbitmap(resource_path(os.path.join("misc", "gui", "icons", "icon.ico")))
            else:
                from tkinter import PhotoImage
                png_path = resource_path(os.path.join("misc", "gui", "icons", "icon.png"))
                if os.path.isfile(png_path):
                    self.iconphoto(True, PhotoImage(file=png_path))
        except Exception:
            pass

    def _toggle_mode(self):
        # grid_remove/grid keeps the row options set in _build_download_tab,
        # so swapping the row does not lose its padding.
        if self.mode.get() == "url":
            self.file_frame.grid_remove()
            self.url_frame.grid()
        else:
            self.url_frame.grid_remove()
            self.file_frame.grid()

    def _paste_url(self):
        try:
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, self.clipboard_get())
        except Exception:
            self._log("Could not read from clipboard.\n")

    def _browse_input_file(self):
        path = filedialog.askopenfilename(
            title="Select URL list file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if path:
            self.file_entry.delete(0, "end")
            self.file_entry.insert(0, path)

    def _browse_dest_dir(self):
        d = filedialog.askdirectory(title="Select download folder")
        if d:
            self.dest_var.set(d)

    def _open_dest(self):
        d = self.dest_var.get().strip() or DOWNLOAD_FOLDER
        _open_in_file_manager(d)

    def _refresh_album_status(self):
        """Update the bottom status bar, safe to call from any thread."""
        with self._active_lock:
            done = self._album_done
            total = self._album_total
            active = list(self._active_files)

        url_part = (f"URL {self._url_index}/{self._url_total}  ·  "
                    if self._url_total > 1 else "")
        if total > 0:
            files_part = "  ·  " + ", ".join(active) if active else ""
            text = f"{url_part}File {done}/{total}{files_part}"
        else:
            text = f"{url_part}Starting…" if url_part else "Starting…"
        self.after(0, lambda t=text: self.status_var.set(t))

    def _on_workers_change(self, value):
        self.workers_label.configure(text=str(int(value)))

    def _on_retries_change(self, value):
        self.retries_label.configure(text=str(int(value)))

    def _collect_settings(self):
        return {
            "download_folder": self.dest_var.get().strip(),
            "max_workers": int(round(self.workers_slider.get())),
            "max_retries": int(round(self.retries_slider.get())),
            "include": self.settings_include.get().strip(),
            "exclude": self.settings_exclude.get().strip(),
            "no_disk_check": bool(self.opt_no_disk_check.get()),
            "no_download_folder": bool(self.opt_no_dl_folder.get()),
            "external_console": bool(self.opt_external_console.get()),
            "disable_server_check": bool(self.opt_disable_server_check.get()),
            "theme": self._current_theme(),
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Theme
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _current_theme() -> str:
        return "dark" if ctk.get_appearance_mode().lower() == "dark" else "light"

    def _theme_glyph(self) -> str:
        """Moon while light (click for dark), sun while dark."""
        return "☾" if self._current_theme() == "light" else "☀"

    def _toggle_theme(self):
        new = "light" if self._current_theme() == "dark" else "dark"
        ctk.set_appearance_mode(new)
        self.theme_btn.configure(text="☾" if new == "light" else "☀")
        self._apply_log_tags()
        save_settings(self._collect_settings())

    def _apply_log_tags(self):
        """Plain Tk text tags cannot take (light, dark) pairs, so resolve them.
        Re-run on every theme toggle to keep the log readable."""
        for tag, colour in (("header", theme.LOG_HEADER),
                            ("ok", theme.LOG_OK),
                            ("fail", theme.LOG_FAIL),
                            ("skip", theme.LOG_SKIP),
                            ("dim", theme.LOG_DIM)):
            self.log.tag_config(tag, foreground=theme.resolve(colour))

    def _on_close(self):
        save_settings(self._collect_settings())
        self.destroy()

    def _log(self, text, tag=None):
        """Append text to the log textbox, safe to call from any thread."""
        def _append():
            self.log.configure(state="normal")
            if tag:
                self.log.insert("end", text, tag)
            else:
                self.log.insert("end", text)
            self.log.see("end")
            self.log.configure(state="disabled")
        self.after(0, _append)

    def _set_running(self, running: bool):
        """Update button/progress states, safe to call from any thread."""
        def _update():
            if running:
                self.run_btn.configure(state="disabled")
                self.pause_btn.configure(state="normal")
                self.stop_btn.configure(state="normal")
                self.progress.start()
                self.progress.configure(mode="indeterminate")
            else:
                self.run_btn.configure(state="normal")
                self.pause_btn.configure(state="disabled")
                self.stop_btn.configure(state="disabled")
                self.progress.stop()
                self.progress.configure(mode="determinate")
                self.progress.set(0)
        self.after(0, _update)

    # ─────────────────────────────────────────────────────────────────────────
    # Download logic
    # ─────────────────────────────────────────────────────────────────────────

    def _start_download(self):
        # Clear log
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

        mode = self.mode.get()
        if mode == "url":
            url = self.url_entry.get().strip()
            if not url:
                self._log("Please enter a Bunkr URL before clicking Download.\n")
                return
            urls = [url]
        else:
            file_path = self.file_entry.get().strip()
            if not file_path:
                self._log("Please select a .txt file containing URLs.\n")
                return
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    urls = [line.strip() for line in f if line.strip()]
                if not urls:
                    self._log("The selected file is empty or contains no valid URLs.\n")
                    return
            except (IOError, OSError) as e:
                self._log(f"Could not read file: {e}\n")
                return

        self._stop_requested = False
        self._force_stop = False
        self._active_proc = None
        self._set_running(True)
        self._url_index = 0
        self._url_total = len(urls)
        self.status_var.set(f"Starting… ({len(urls)} URL{'s' if len(urls) > 1 else ''})")
        self._worker_thread = threading.Thread(
            target=self._run_batch, args=(urls,), daemon=True)
        self._worker_thread.start()

    def _pause(self):
        """Let the current download finish, skip the rest of the batch.

        Partial files are kept as `.temp`; already-completed files in the album
        are skipped automatically on the next run.
        """
        self._stop_requested = True
        self._log("\n[Pause requested. Current download will finish, then stop.]\n",
                  tag="dim")
        self.status_var.set("Pausing…")

    def _stop(self):
        """Force-kill the current download immediately.

        The downloader always runs in a child process, so kill() ends it instantly,
        including any in-flight HTTP reads and thread-pool workers. Partial `.temp`
        files are left behind and will be re-attempted on the next run.
        """
        self._stop_requested = True
        self._force_stop = True
        self._log("\n[Force stop. Killing current download.]\n", tag="fail")
        self.status_var.set("Stopping…")
        if self._active_proc is not None:
            try:
                self._active_proc.kill()
            except Exception:
                pass

    def _build_downloader_args(self, url, *, include_ui_flag):
        """Build the argv list passed to the downloader for a single URL."""
        args = [url]
        if include_ui_flag:
            args.append("--disable-ui")

        dest = self.dest_var.get().strip()
        if dest:
            args += ["--custom-path", dest]

        include = self.settings_include.get().strip().split()
        exclude = self.settings_exclude.get().strip().split()
        if include:
            args += ["--include"] + include
        if exclude:
            args += ["--ignore"] + exclude

        args += ["--max-retries", str(int(self.retries_slider.get()))]
        if self.opt_no_disk_check.get():
            args.append("--disable-disk-check")
        if self.opt_disable_server_check.get():
            args.append("--disable-server-check")
        if dest or self.opt_no_dl_folder.get():
            args.append("--no-download-folder")

        return args

    def _stream_subprocess(self, proc):
        """Read child stdout line-by-line, parse GUI markers, write the rest to log."""
        for raw in iter(proc.stdout.readline, ""):
            line = raw.rstrip("\r\n")
            if not line:
                self._log("\n")
                continue

            if line.startswith("__GUI_TOTAL__:"):
                try:
                    total = int(line.split(":", 1)[1])
                except ValueError:
                    continue
                with self._active_lock:
                    self._album_total = total
                    self._album_done = 0
                    self._active_files = []
                self._refresh_album_status()
                continue

            if line.startswith("__GUI_START__:"):
                fname = line.split(":", 1)[1]
                with self._active_lock:
                    self._active_files.append(fname)
                self._refresh_album_status()
                self._log(f"  → {fname}\n")
                continue

            if line.startswith("__GUI_END__:"):
                fname = line.split(":", 1)[1]
                with self._active_lock:
                    if fname in self._active_files:
                        self._active_files.remove(fname)
                    self._album_done += 1
                self._refresh_album_status()
                continue

            # Plain log line from the backend. Colorize via the IORedirector
            # classifier logic (same keywords).
            lower = line.lower()
            if "download failed" in lower or "error" in lower or "exceeded" in lower:
                tag = "fail"
            elif "skipped" in lower or "already been downloaded" in lower:
                tag = "skip"
            elif "completed" in lower or "success" in lower:
                tag = "ok"
            else:
                tag = None
            self._log(line + "\n", tag=tag)

        proc.stdout.close()

    def _self_invoke_cmd(self, extra_args):
        """Build the command line that re-launches this program in runner mode.

        Works for both the PyInstaller bundle (self-execs the .exe) and source
        mode (re-invokes python.exe with gui.py)."""
        sentinel = "--gui-runner"
        if IS_FROZEN:
            return [sys.executable, sentinel, *extra_args]
        script = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else "gui.py"
        return [_child_python_exe(), script, sentinel, *extra_args]

    def _run_batch(self, urls):
        external = self.opt_external_console.get()
        total = len(urls)
        completed = 0
        failed = 0

        for i, url in enumerate(urls):
            if self._stop_requested:
                self._log(f"\n[Stopped. Skipping {total - i} remaining URL(s)]\n",
                          tag="dim")
                self.after(0, lambda: self.status_var.set(
                    f"Stopped. {completed} done, {failed} failed"))
                break

            # Reset per-album counters; the LiveManager patch will fill in the
            # totals once the album page is parsed.
            with self._active_lock:
                self._album_total = 0
                self._album_done = 0
                self._active_files = []
            self._url_index = i + 1
            self._url_total = total
            self._refresh_album_status()

            self._log(f"\n{'─' * 60}\n", tag="header")
            self._log(f"  [{i + 1}/{total}]  {url}\n", tag="header")
            self._log(f"{'─' * 60}\n\n", tag="header")

            self._force_stop = False
            try:
                if external:
                    # Detached console with the full Rich UI (progress bars +
                    # log table). No stdout capture, no GUI markers.
                    # A frozen build has no downloader.py next to it, so it
                    # self-invokes in plain CLI mode instead (see __main__).
                    entry = ["--cli"] if IS_FROZEN else ["downloader.py"]
                    dl_cmd = [sys.executable, *entry,
                              *self._build_downloader_args(url, include_ui_flag=False)]
                    if platform.system() == "Windows":
                        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
                        self._active_proc = subprocess.Popen(dl_cmd, creationflags=flags)
                        self._log("  (running in detached console window)\n", tag="dim")
                    else:
                        term_prefix = _find_terminal_emulator()
                        if term_prefix:
                            self._active_proc = subprocess.Popen([*term_prefix, *dl_cmd])
                            self._log("  (running in detached console window)\n", tag="dim")
                        else:
                            self._log(
                                "  (no terminal emulator found. Running without a "
                                "detached console)\n", tag="dim")
                            self._active_proc = subprocess.Popen(dl_cmd)
                    rc = self._active_proc.wait()
                else:
                    # Hidden child. Either the bundled .exe self-invoking in
                    # runner mode, or `python gui.py --gui-runner …` in source
                    # mode. Killable instantly via Stop.
                    cmd = self._self_invoke_cmd(
                        self._build_downloader_args(url, include_ui_flag=True))
                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    self._active_proc = subprocess.Popen(
                        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding="utf-8", errors="replace",
                        bufsize=1, creationflags=flags,
                    )
                    self._stream_subprocess(self._active_proc)
                    rc = self._active_proc.wait()

                self._active_proc = None
                if self._force_stop:
                    failed += 1
                    self._log(f"\n  [STOPPED]  {url}\n", tag="fail")
                elif rc == 0:
                    completed += 1
                    self._log(f"\n  [OK]  Finished: {url}\n", tag="ok")
                else:
                    failed += 1
                    self._log(f"\n  [FAIL]  {url} exited with code {rc}\n",
                              tag="fail")

            except Exception as e:
                failed += 1
                self._log(f"\n  [FAIL]  Error downloading {url}:\n     {e}\n",
                          tag="fail")

        else:
            # Loop completed without break
            summary = f"Done. {completed} succeeded"
            if failed:
                summary += f", {failed} failed"
            self._log(f"\n{'═' * 60}\n  {summary}\n{'═' * 60}\n")
            self.after(0, lambda s=summary: self.status_var.set(s))

            # Open destination folder after last download
            dest = self.dest_var.get().strip() or DOWNLOAD_FOLDER
            _open_in_file_manager(dest)

        # Clear the per-file label so it doesn't show stale info
        with self._active_lock:
            self._album_total = 0
            self._album_done = 0
            self._active_files = []
        self._refresh_album_status()

        self._set_running(False)


def _run_as_gui_runner():
    """Run the downloader inside this process, emitting GUI marker lines.

    Triggered when the executable is launched with `--gui-runner` as the first
    argument. The bundled .exe self-invokes in this mode so the GUI can spawn
    download children without needing a separate runner binary alongside.
    """
    import asyncio
    import logging

    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")

    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    from src.downloaders import media_downloader as _md
    from src.managers import live_manager as _lm

    _orig_add = _lm.LiveManager.add_overall_task

    def _wrap_add(self, description, num_tasks):
        print(f"__GUI_TOTAL__:{num_tasks}", flush=True)
        return _orig_add(self, description, num_tasks)

    _lm.LiveManager.add_overall_task = _wrap_add

    _orig_dl = _md.MediaDownloader.download

    def _safe_text(s: str) -> str:
        enc = sys.stdout.encoding or "utf-8"
        return s.encode(enc, errors="replace").decode(enc)

    def _wrap_dl(self):
        fname = _safe_text(self.download_info.filename)
        print(f"__GUI_START__:{fname}", flush=True)
        try:
            return _orig_dl(self)
        finally:
            print(f"__GUI_END__:{fname}", flush=True)

    _md.MediaDownloader.download = _wrap_dl

    import downloader as _d
    _d.clear_terminal = lambda: None
    asyncio.run(_d.main())


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--gui-runner":
        # Strip the sentinel so the downstream argparse sees the real args.
        del sys.argv[1]
        _run_as_gui_runner()
        sys.exit(0)

    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        # Plain CLI downloader (full Rich UI) from the frozen build, e.g.
        # `BunkrDownloader-x86_64.AppImage --cli <url>`.
        del sys.argv[1]
        import asyncio
        import downloader as _d
        asyncio.run(_d.main())
        sys.exit(0)

    app = DownloaderUI()
    app.mainloop()
