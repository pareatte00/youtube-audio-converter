from __future__ import annotations

import ctypes
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import tkinter.font as tkfont
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


APP_TITLE = "YouTube Audio Converter"
OUTPUT_TEMPLATE = "%(title).180B [%(id)s].%(ext)s"
DOWNLOAD_RE = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")
YT_DLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FONT_FILE_NAME = "Outfit-Regular.ttf"
FONT_FAMILY = "Outfit"
APP_FONT_FAMILY = "Segoe UI"


@dataclass(frozen=True)
class ConversionMode:
    key: str
    label: str
    detail: str
    needs_ffmpeg: bool


MODES = [
    ConversionMode(
        key="original",
        label="Original best audio",
        detail="Fastest and best quality. Keeps YouTube's best audio stream without re-encoding.",
        needs_ffmpeg=False,
    ),
    ConversionMode(
        key="mp3_v0",
        label="MP3 V0",
        detail="Recommended MP3 mode. High quality, efficient file size, broad compatibility.",
        needs_ffmpeg=True,
    ),
    ConversionMode(
        key="mp3_320",
        label="MP3 320 kbps",
        detail="Large MP3 files. Useful only when a tool requires 320 kbps.",
        needs_ffmpeg=True,
    ),
    ConversionMode(
        key="m4a",
        label="M4A",
        detail="Good compatibility without forcing MP3. May repackage or convert depending on source.",
        needs_ffmpeg=True,
    ),
]


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS).resolve()  # type: ignore[attr-defined]
    return get_app_dir()


def find_font_file() -> Path | None:
    for font_path in (
        get_app_dir() / "fonts" / FONT_FILE_NAME,
        get_app_dir() / "assets" / "fonts" / FONT_FILE_NAME,
        get_resource_dir() / "assets" / "fonts" / FONT_FILE_NAME,
    ):
        if font_path.exists():
            return font_path
    return None


def register_font(font_path: Path) -> None:
    if os.name != "nt":
        return

    ctypes.windll.gdi32.AddFontResourceExW(str(font_path), 0x10, 0)


def app_font(size: int, weight: str = "normal") -> tuple[str, int, str]:
    return (APP_FONT_FAMILY, size, weight)


def configure_app_fonts(root: tk.Tk) -> None:
    global APP_FONT_FAMILY

    font_path = find_font_file()
    if font_path:
        register_font(font_path)

    available_families = set(tkfont.families(root))
    APP_FONT_FAMILY = FONT_FAMILY if FONT_FAMILY in available_families else "Segoe UI"

    named_fonts = {
        "TkDefaultFont": (10, "normal"),
        "TkTextFont": (10, "normal"),
        "TkMenuFont": (10, "normal"),
        "TkHeadingFont": (10, "bold"),
        "TkCaptionFont": (10, "normal"),
        "TkSmallCaptionFont": (9, "normal"),
        "TkIconFont": (10, "normal"),
        "TkTooltipFont": (9, "normal"),
    }

    for font_name, (size, weight) in named_fonts.items():
        try:
            tkfont.nametofont(font_name).configure(family=APP_FONT_FAMILY, size=size, weight=weight)
        except tk.TclError:
            continue


def find_bundled_tool(exe_name: str) -> str | None:
    for tool in (
        get_app_dir() / "bin" / exe_name,
        get_resource_dir() / "bin" / exe_name,
    ):
        if tool.exists():
            return str(tool)
    return None


def find_tool(command_name: str, exe_name: str) -> str | None:
    return find_bundled_tool(exe_name) or shutil.which(command_name) or shutil.which(exe_name)


def get_embedded_ytdlp_command() -> list[str] | None:
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        return None

    if getattr(sys, "frozen", False):
        return [sys.executable, "--yt-dlp-cli"]

    return [sys.executable, str(Path(__file__).resolve()), "--yt-dlp-cli"]


def get_ytdlp_command() -> list[str] | None:
    local_ytdlp = find_bundled_tool("yt-dlp.exe")
    if local_ytdlp:
        return [local_ytdlp]

    embedded = get_embedded_ytdlp_command()
    if embedded:
        return embedded

    path_ytdlp = shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")
    if path_ytdlp:
        return [path_ytdlp]
    return None


def get_ytdlp_status_label() -> str:
    local_ytdlp = find_bundled_tool("yt-dlp.exe")
    if local_ytdlp:
        return local_ytdlp
    if get_embedded_ytdlp_command():
        return "embedded"
    return shutil.which("yt-dlp") or shutil.which("yt-dlp.exe") or "missing"


def default_download_dir() -> Path:
    downloads = Path.home() / "Downloads"
    if downloads.exists():
        return downloads / "YouTube Audio"
    return get_app_dir() / "downloads"


class YouTubeAudioConverterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.process: subprocess.Popen[str] | None = None
        self.cancel_requested = False

        self.url_var = tk.StringVar()
        self.output_dir_var = tk.StringVar(value=str(default_download_dir()))
        self.mode_var = tk.StringVar(value=MODES[1].label)
        self.mode_detail_var = tk.StringVar()
        self.allow_playlist_var = tk.BooleanVar(value=False)
        self.embed_metadata_var = tk.BooleanVar(value=True)
        self.ytdlp_status_var = tk.StringVar()
        self.ffmpeg_status_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready")
        self.progress_var = tk.DoubleVar(value=0)

        self.mode_by_label = {mode.label: mode for mode in MODES}

        self.build_ui()
        self.refresh_tools()
        self.update_mode_detail()
        self.root.after(100, self.drain_events)

    def build_ui(self) -> None:
        self.root.title(APP_TITLE)
        self.root.geometry("760x650")
        self.root.minsize(640, 570)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        main = ttk.Frame(self.root, padding=18)
        main.grid(row=0, column=0, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(8, weight=1)

        ttk.Label(main, text=APP_TITLE, font=app_font(18, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(
            main,
            text="For videos you own, created, or have permission to download.",
            foreground="#666666",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        source = ttk.LabelFrame(main, text="Source", padding=12)
        source.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        source.columnconfigure(0, weight=1)
        self.url_entry = ttk.Entry(source, textvariable=self.url_var)
        self.url_entry.grid(row=0, column=0, sticky="ew")
        self.url_entry.focus_set()

        output = ttk.LabelFrame(main, text="Output", padding=12)
        output.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        output.columnconfigure(0, weight=1)
        ttk.Entry(output, textvariable=self.output_dir_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(output, text="Browse", command=self.browse_output_dir).grid(row=0, column=1, padx=(8, 0))

        mode_frame = ttk.LabelFrame(main, text="Quality", padding=12)
        mode_frame.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        mode_frame.columnconfigure(0, weight=1)
        self.mode_select = ttk.Combobox(
            mode_frame,
            state="readonly",
            textvariable=self.mode_var,
            values=[mode.label for mode in MODES],
        )
        self.mode_select.grid(row=0, column=0, sticky="ew")
        self.mode_select.bind("<<ComboboxSelected>>", lambda _event: self.update_mode_detail())
        ttk.Label(mode_frame, textvariable=self.mode_detail_var, foreground="#666666", wraplength=680).grid(
            row=1,
            column=0,
            sticky="ew",
            pady=(8, 0),
        )

        options = ttk.Frame(mode_frame)
        options.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        ttk.Checkbutton(options, text="Allow playlist", variable=self.allow_playlist_var).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(
            options,
            text="Embed metadata and thumbnail when converting",
            variable=self.embed_metadata_var,
        ).grid(row=0, column=1, sticky="w", padx=(18, 0))

        tools = ttk.LabelFrame(main, text="Tools", padding=12)
        tools.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        tools.columnconfigure(0, weight=1)
        ttk.Label(tools, textvariable=self.ytdlp_status_var).grid(row=0, column=0, sticky="w")
        ttk.Label(tools, textvariable=self.ffmpeg_status_var).grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Button(tools, text="Install tools", command=self.install_tools).grid(row=0, column=2, rowspan=2, padx=(12, 0))
        ttk.Button(tools, text="Refresh", command=self.refresh_tools).grid(row=0, column=3, rowspan=2, padx=(8, 0))
        ttk.Button(tools, text="Update yt-dlp", command=self.update_ytdlp).grid(row=0, column=4, rowspan=2, padx=(8, 0))

        actions = ttk.Frame(main)
        actions.grid(row=6, column=0, sticky="ew", pady=(14, 0))
        actions.columnconfigure(0, weight=1)
        self.convert_button = ttk.Button(actions, text="Convert", command=self.start_conversion)
        self.convert_button.grid(row=0, column=1)
        self.cancel_button = ttk.Button(actions, text="Cancel", command=self.cancel_conversion, state="disabled")
        self.cancel_button.grid(row=0, column=2, padx=(8, 0))
        ttk.Button(actions, text="Open folder", command=self.open_output_dir).grid(row=0, column=3, padx=(8, 0))

        progress_frame = ttk.Frame(main)
        progress_frame.grid(row=7, column=0, sticky="ew", pady=(12, 0))
        progress_frame.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(progress_frame, variable=self.progress_var, maximum=100)
        self.progress.grid(row=0, column=0, sticky="ew")
        ttk.Label(progress_frame, textvariable=self.status_var).grid(row=1, column=0, sticky="w", pady=(6, 0))

        log_frame = ttk.LabelFrame(main, text="Log", padding=8)
        log_frame.grid(row=8, column=0, sticky="nsew", pady=(12, 0))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, font=app_font(10), height=10, wrap="word", state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scrollbar.set)

    def current_mode(self) -> ConversionMode:
        return self.mode_by_label[self.mode_var.get()]

    def update_mode_detail(self) -> None:
        self.mode_detail_var.set(self.current_mode().detail)

    def refresh_tools(self) -> None:
        ffmpeg = find_tool("ffmpeg", "ffmpeg.exe")
        self.ytdlp_status_var.set(f"yt-dlp: {get_ytdlp_status_label()}")
        self.ffmpeg_status_var.set(f"ffmpeg: {ffmpeg or 'missing'}")

    def browse_output_dir(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.output_dir_var.get() or str(Path.home()))
        if selected:
            self.output_dir_var.set(selected)

    def append_log(self, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def set_running(self, running: bool) -> None:
        state = "disabled" if running else "normal"
        self.convert_button.configure(state=state)
        self.mode_select.configure(state="disabled" if running else "readonly")
        self.cancel_button.configure(state="normal" if running and self.process else "disabled")

    def build_command(self, url: str, output_dir: Path, mode: ConversionMode) -> list[str]:
        ytdlp_command = get_ytdlp_command()
        if not ytdlp_command:
            raise RuntimeError("yt-dlp is missing. Click Install tools, then try again.")

        command = [
            *ytdlp_command,
            "--newline",
            "--progress",
            "--windows-filenames",
            "--no-mtime",
            "-o",
            str(output_dir / OUTPUT_TEMPLATE),
        ]

        if not self.allow_playlist_var.get():
            command.append("--no-playlist")

        if mode.key == "original":
            command.extend(["-f", "bestaudio/best"])
        else:
            ffmpeg = find_tool("ffmpeg", "ffmpeg.exe")
            if not ffmpeg:
                raise RuntimeError("ffmpeg is missing. Click Install tools, then try again.")

            audio_format = "mp3"
            quality = "0"
            if mode.key == "mp3_320":
                quality = "320K"
            elif mode.key == "m4a":
                audio_format = "m4a"

            command.extend([
                "-f",
                "bestaudio/best",
                "-x",
                "--audio-format",
                audio_format,
                "--audio-quality",
                quality,
                "--ffmpeg-location",
                ffmpeg,
            ])

            if self.embed_metadata_var.get():
                command.append("--embed-metadata")
                if mode.key != "m4a":
                    command.append("--embed-thumbnail")

        command.append(url)
        return command

    def start_conversion(self) -> None:
        if self.process:
            return

        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning(APP_TITLE, "Paste a YouTube URL first.")
            return

        output_dir = Path(self.output_dir_var.get()).expanduser()
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            command = self.build_command(url, output_dir, self.current_mode())
        except RuntimeError as error:
            messagebox.showerror(APP_TITLE, str(error))
            self.refresh_tools()
            return

        self.cancel_requested = False
        self.clear_log()
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress_var.set(0)
        self.status_var.set("Starting...")
        self.set_running(True)
        self.append_log(f"Output: {output_dir}\n")
        self.append_log(f"Mode: {self.current_mode().label}\n\n")
        self.start_worker(command, cancellable=True)

    def start_worker(self, command: list[str], cancellable: bool = False) -> None:
        self.cancel_button.configure(state="normal" if cancellable else "disabled")
        worker = threading.Thread(target=self.run_command, args=(command,), daemon=True)
        worker.start()

    def run_command(self, command: list[str]) -> None:
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            self.process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )

            if self.process.stdout:
                for line in self.process.stdout:
                    self.events.put(("log", line))
                    match = DOWNLOAD_RE.search(line)
                    if match:
                        self.events.put(("progress", float(match.group(1))))
                    elif line.startswith("[ExtractAudio]") or line.startswith("[Metadata]") or line.startswith("[EmbedThumbnail]"):
                        self.events.put(("phase", "Finishing audio..."))

            return_code = self.process.wait()
            self.events.put(("done", return_code))
        except Exception as error:
            self.events.put(("error", str(error)))

    def install_tools(self) -> None:
        if self.process:
            return

        self.clear_log()
        self.progress.configure(mode="indeterminate")
        self.progress.start(12)
        self.status_var.set("Installing tools...")
        self.set_running(True)
        self.cancel_button.configure(state="disabled")
        worker = threading.Thread(target=self.install_tools_worker, daemon=True)
        worker.start()

    def install_tools_worker(self) -> None:
        try:
            bin_dir = get_app_dir() / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            self.events.put(("log", f"Installing portable tools to {bin_dir}\n"))
            try:
                self.install_tools_with_python(bin_dir)
            except Exception as error:
                self.events.put(("log", f"Python package install failed: {error}\n"))
                self.events.put(("log", "Falling back to direct downloads...\n"))
                self.install_tools_with_downloads(bin_dir)

            self.events.put(("tools_done", 0))
        except Exception as error:
            self.events.put(("error", str(error)))

    def install_tools_with_python(self, bin_dir: Path) -> None:
        python = shutil.which("python")
        if not python:
            raise RuntimeError("python was not found on PATH")

        self.events.put(("log", "Installing/updating yt-dlp and imageio-ffmpeg...\n"))
        result = subprocess.run(
            [python, "-m", "pip", "install", "--upgrade", "yt-dlp", "imageio-ffmpeg"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        self.events.put(("log", result.stdout))

        ytdlp = subprocess.check_output(
            [
                python,
                "-c",
                (
                    "import pathlib, sysconfig; "
                    "scripts = pathlib.Path(sysconfig.get_path('scripts')); "
                    "candidates = [scripts / 'yt-dlp.exe', scripts / 'yt-dlp']; "
                    "print(next(str(path) for path in candidates if path.exists()))"
                ),
            ],
            text=True,
        ).strip()
        ffmpeg = subprocess.check_output(
            [python, "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
            text=True,
        ).strip()

        shutil.copy2(ytdlp, bin_dir / "yt-dlp.exe")
        shutil.copy2(ffmpeg, bin_dir / "ffmpeg.exe")

    def install_tools_with_downloads(self, bin_dir: Path) -> None:
        temp_dir = Path(tempfile.mkdtemp(prefix="youtube-audio-converter-"))
        ffmpeg_zip = temp_dir / "ffmpeg.zip"

        self.events.put(("log", "Downloading yt-dlp...\n"))
        urllib.request.urlretrieve(YT_DLP_URL, bin_dir / "yt-dlp.exe")

        self.events.put(("log", "Downloading ffmpeg...\n"))
        urllib.request.urlretrieve(FFMPEG_URL, ffmpeg_zip)

        self.events.put(("log", "Extracting ffmpeg...\n"))
        with zipfile.ZipFile(ffmpeg_zip) as archive:
            ffmpeg_member = next((name for name in archive.namelist() if name.endswith("/bin/ffmpeg.exe")), None)
            if not ffmpeg_member:
                raise RuntimeError("Could not find ffmpeg.exe in the downloaded archive.")

            with archive.open(ffmpeg_member) as source:
                with (bin_dir / "ffmpeg.exe").open("wb") as target:
                    shutil.copyfileobj(source, target)

    def update_ytdlp(self) -> None:
        ytdlp = find_tool("yt-dlp", "yt-dlp.exe")
        if not ytdlp:
            messagebox.showinfo(
                APP_TITLE,
                "This app has embedded yt-dlp. Click Install tools if you want a local updatable copy.",
            )
            return

        self.clear_log()
        self.status_var.set("Updating yt-dlp...")
        self.set_running(True)
        self.cancel_button.configure(state="disabled")
        self.start_worker([ytdlp, "-U"])

    def cancel_conversion(self) -> None:
        if not self.process:
            return
        self.cancel_requested = True
        self.status_var.set("Cancelling...")
        self.process.terminate()

    def open_output_dir(self) -> None:
        output_dir = Path(self.output_dir_var.get()).expanduser()
        output_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(output_dir)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(output_dir)])
        else:
            subprocess.Popen(["xdg-open", str(output_dir)])

    def clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def drain_events(self) -> None:
        while True:
            try:
                event, value = self.events.get_nowait()
            except queue.Empty:
                break

            if event == "log":
                self.append_log(str(value))
            elif event == "progress":
                self.progress.stop()
                self.progress.configure(mode="determinate")
                self.progress_var.set(float(value))
                self.status_var.set(f"Downloading... {float(value):.1f}%")
            elif event == "phase":
                self.progress.configure(mode="indeterminate")
                self.progress.start(12)
                self.status_var.set(str(value))
            elif event == "done":
                self.finish_process(int(value))
            elif event == "tools_done":
                self.finish_tools_install()
            elif event == "error":
                self.finish_with_error(str(value))

        self.root.after(100, self.drain_events)

    def finish_process(self, return_code: int) -> None:
        self.process = None
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.set_running(False)
        self.refresh_tools()

        if self.cancel_requested:
            self.progress_var.set(0)
            self.status_var.set("Cancelled")
            return

        if return_code == 0:
            self.progress_var.set(100)
            self.status_var.set("Complete")
            self.append_log("\nDone.\n")
            return

        self.progress_var.set(0)
        self.status_var.set("Failed")
        self.append_log(f"\nFailed with exit code {return_code}.\n")

    def finish_tools_install(self) -> None:
        self.process = None
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress_var.set(100)
        self.status_var.set("Tools installed")
        self.set_running(False)
        self.refresh_tools()
        self.append_log("\nTools installed. You can convert now.\n")

    def finish_with_error(self, error: str) -> None:
        self.process = None
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress_var.set(0)
        self.status_var.set("Failed")
        self.set_running(False)
        self.append_log(f"\n{error}\n")
        self.refresh_tools()


def print_tool_status() -> None:
    print(f"yt-dlp={get_ytdlp_status_label()}")
    print(f"ffmpeg={find_tool('ffmpeg', 'ffmpeg.exe') or 'missing'}")


def main() -> None:
    if "--yt-dlp-cli" in sys.argv:
        from yt_dlp import main as yt_dlp_main

        raise SystemExit(yt_dlp_main(sys.argv[2:]) or 0)

    if "--check-tools" in sys.argv:
        print_tool_status()
        return

    root = tk.Tk()
    configure_app_fonts(root)
    YouTubeAudioConverterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
