import base64
import ctypes
import hashlib
import hmac
import io
import json
import mimetypes
import os
import queue
import secrets
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tkinter import (
    BOTH,
    END,
    LEFT,
    RIGHT,
    X,
    Y,
    Button,
    Canvas,
    Entry,
    Frame,
    Label,
    Listbox,
    Menu,
    Message,
    Scrollbar,
    StringVar,
    Tk,
    Toplevel,
    filedialog,
    messagebox,
    simpledialog,
)
from tkinter import ttk
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk
import vault_settings
import vault_transfers
import vault_instance


APP_NAME = "H保险柜"
APP_BG = "#F3F6F5"
SURFACE = "#FFFFFF"
SURFACE_SOFT = "#F7FAF9"
BORDER = "#DDE6E3"
TEXT = "#24312F"
MUTED = "#7D8B88"
TEAL = "#2C9188"
TEAL_DARK = "#23776F"
TEAL_SOFT = "#E8F5F2"
DANGER = "#B34F5A"
NEUTRAL_HOVER = "#E9EFED"
ACCENT_HOVER = "#D7EEE9"
PRIMARY_HOVER = "#23776F"
DANGER_SOFT = "#F9E9EB"
DANGER_HOVER = "#F4D9DD"
DROP_BG = "#F2FAF8"
DROP_BORDER = "#9DCEC8"
THEMES = {
    "light": {
        "APP_BG": "#F3F6F5", "SURFACE": "#FFFFFF", "SURFACE_SOFT": "#F7FAF9",
        "BORDER": "#DDE6E3", "TEXT": "#24312F", "MUTED": "#7D8B88",
        "TEAL": "#2C9188", "TEAL_DARK": "#23776F", "TEAL_SOFT": "#E8F5F2",
        "DANGER": "#B34F5A", "NEUTRAL_HOVER": "#E9EFED", "ACCENT_HOVER": "#D7EEE9",
        "PRIMARY_HOVER": "#23776F", "DANGER_SOFT": "#F9E9EB", "DANGER_HOVER": "#F4D9DD",
        "DROP_BG": "#F2FAF8", "DROP_BORDER": "#9DCEC8",
    },
    "dark": {
        "APP_BG": "#212426", "SURFACE": "#1B1E20", "SURFACE_SOFT": "#282C2E",
        "BORDER": "#414648", "TEXT": "#F0F2F0", "MUTED": "#B4BCBA",
        "TEAL": "#87CFBF", "TEAL_DARK": "#9AE0D0", "TEAL_SOFT": "#304541",
        "DANGER": "#F0808B", "NEUTRAL_HOVER": "#2C3835", "ACCENT_HOVER": "#30514C",
        "PRIMARY_HOVER": "#A5E6D7", "DANGER_SOFT": "#3A2529", "DANGER_HOVER": "#4A2C31",
        "DROP_BG": "#252A2B", "DROP_BORDER": "#687774",
    },
}
OLD_DATA_DIR_NAME = "小胡保险柜数据"
DATA_DIR_NAME = "Rx9Qm4Lp7Vt2Ns8K"
VAULT_PATH_PARTS = ("Q7mR2xN8", "p4Vk9Tz1", "L8sW3aD6", "n5Yq2Cb7")
CONFIG_FILE = "vault.json"
RECORDS_FILE = "records.xhlog"
FILES_DIR = "files"
TEMP_DIR = "temp_open"
PBKDF2_ROUNDS = 260_000
AUTO_LOCK_MS = 10 * 60 * 1000
DECOY_TOP_LEVEL_COUNT = 20
DECOY_BUCKETS_PER_LEVEL = 20
DECOY_FILES_PER_BUCKET = 5
VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".wmv", ".flv", ".webm", ".m4v",
    ".mpg", ".mpeg", ".mts", ".m2ts", ".ts", ".vob", ".3gp", ".3g2",
    ".ogv", ".f4v", ".rm", ".rmvb", ".asf", ".divx", ".mxf",
    ".m2v", ".hevc", ".h264", ".264", ".y4m",
}
DOCUMENT_EXTENSIONS = {".doc", ".docx", ".pdf", ".txt", ".rtf", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".md"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".heif"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".wma"}
ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"}


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


ROOT_DIR = app_dir()
DATA_ROOT = ROOT_DIR / DATA_DIR_NAME
VAULT_DIR = DATA_ROOT.joinpath(*VAULT_PATH_PARTS)
FILES_PATH = VAULT_DIR / FILES_DIR
TEMP_PATH = VAULT_DIR / TEMP_DIR
CONFIG_PATH = VAULT_DIR / CONFIG_FILE
RECORDS_PATH = VAULT_DIR / RECORDS_FILE


def configure_paths(root_dir: Path) -> None:
    global ROOT_DIR, DATA_ROOT, VAULT_DIR, FILES_PATH, TEMP_PATH, CONFIG_PATH, RECORDS_PATH
    ROOT_DIR = Path(root_dir).resolve()
    DATA_ROOT = ROOT_DIR / DATA_DIR_NAME
    VAULT_DIR = DATA_ROOT.joinpath(*VAULT_PATH_PARTS)
    FILES_PATH = VAULT_DIR / FILES_DIR
    TEMP_PATH = VAULT_DIR / TEMP_DIR
    CONFIG_PATH = VAULT_DIR / CONFIG_FILE
    RECORDS_PATH = VAULT_DIR / RECORDS_FILE


def now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def normalize_theme(value) -> str:
    return value if value in THEMES else "light"


def apply_theme_palette(theme: str) -> None:
    global APP_BG, SURFACE, SURFACE_SOFT, BORDER, TEXT, MUTED, TEAL, TEAL_DARK, TEAL_SOFT, DANGER
    global NEUTRAL_HOVER, ACCENT_HOVER, PRIMARY_HOVER, DANGER_SOFT, DANGER_HOVER, DROP_BG, DROP_BORDER
    palette = THEMES[normalize_theme(theme)]
    APP_BG = palette["APP_BG"]
    SURFACE = palette["SURFACE"]
    SURFACE_SOFT = palette["SURFACE_SOFT"]
    BORDER = palette["BORDER"]
    TEXT = palette["TEXT"]
    MUTED = palette["MUTED"]
    TEAL = palette["TEAL"]
    TEAL_DARK = palette["TEAL_DARK"]
    TEAL_SOFT = palette["TEAL_SOFT"]
    DANGER = palette["DANGER"]
    NEUTRAL_HOVER = palette["NEUTRAL_HOVER"]
    ACCENT_HOVER = palette["ACCENT_HOVER"]
    PRIMARY_HOVER = palette["PRIMARY_HOVER"]
    DANGER_SOFT = palette["DANGER_SOFT"]
    DANGER_HOVER = palette["DANGER_HOVER"]
    DROP_BG = palette["DROP_BG"]
    DROP_BORDER = palette["DROP_BORDER"]


def atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def derive_key(secret: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, PBKDF2_ROUNDS, dklen=32)


def subkey(key: bytes, label: bytes) -> bytes:
    return hmac.new(key, label, hashlib.sha256).digest()


def xor_stream(key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray(len(data))
    pos = 0
    counter = 0
    while pos < len(data):
        block = hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        take = min(len(block), len(data) - pos)
        for i in range(take):
            out[pos + i] = data[pos + i] ^ block[i]
        pos += take
        counter += 1
    return bytes(out)


def encrypt_bytes(key: bytes, plain: bytes, purpose: str) -> dict:
    nonce = secrets.token_bytes(16)
    enc_key = subkey(key, b"enc:" + purpose.encode("utf-8"))
    mac_key = subkey(key, b"mac:" + purpose.encode("utf-8"))
    cipher = xor_stream(enc_key, nonce, plain)
    tag = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
    return {"nonce": b64(nonce), "cipher": b64(cipher), "tag": b64(tag)}


def decrypt_bytes(key: bytes, box: dict, purpose: str) -> bytes:
    nonce = unb64(box["nonce"])
    cipher = unb64(box["cipher"])
    tag = unb64(box["tag"])
    mac_key = subkey(key, b"mac:" + purpose.encode("utf-8"))
    expected = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("bad key or damaged data")
    enc_key = subkey(key, b"enc:" + purpose.encode("utf-8"))
    return xor_stream(enc_key, nonce, cipher)


def make_one_time_key() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(20))


def file_type_for(path: Path, is_folder: bool = False) -> str:
    if is_folder:
        return "文件夹"
    ext = path.suffix.lower().lstrip(".")
    if not ext:
        return "文件"
    return ext.upper()


def is_video_name(name: str | Path) -> bool:
    path = Path(name)
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        return True
    mime_type, _ = mimetypes.guess_type(path.name)
    return bool(mime_type and mime_type.startswith("video/"))


def record_category(rec: dict) -> str:
    if rec.get("kind") == "folder":
        return "其他"
    suffix = Path(rec.get("name", "")).suffix.lower()
    if suffix in DOCUMENT_EXTENSIONS:
        return "文档"
    if suffix in IMAGE_EXTENSIONS:
        return "图片"
    if is_video_name(rec.get("name", "")):
        return "视频"
    if suffix in AUDIO_EXTENSIONS:
        return "音频"
    if suffix in ARCHIVE_EXTENSIONS:
        return "压缩包"
    return "其他"


def filter_records(records: list[dict], category: str, include_deleted: bool = False) -> list[dict]:
    if category == "回收站":
        return [rec for rec in records if rec.get("deleted")]
    visible = list(records) if include_deleted else [rec for rec in records if not rec.get("deleted")]
    if category == "全部文件":
        return visible
    return [rec for rec in visible if record_category(rec) == category]


def filter_history(entries: list[dict], action: str) -> list[dict]:
    if action == "全部":
        return list(entries)
    return [entry for entry in entries if entry.get("action") == action]


def category_button_text(label: str, counts: dict[str, int]) -> str:
    return f"{label}     {counts[label]}" if label in counts else label


def resolve_action_records(records: list[dict], checked_ids: set[str], focused_id: str | None) -> list[dict]:
    checked = [rec for rec in records if rec.get("id") in checked_ids]
    if checked:
        return checked
    if focused_id:
        focused = next((rec for rec in records if rec.get("id") == focused_id), None)
        if focused:
            return [focused]
    return []


def format_size(size: int | None) -> str:
    if size is None:
        return "-"
    value = float(max(0, size))
    units = ("B", "KB", "MB", "GB", "TB")
    unit = units[0]
    for unit in units:
        if value < 1024 or unit == units[-1]:
            break
        value /= 1024
    if unit == "B":
        return f"{int(value)} B"
    return f"{value:.1f} {unit}"


class _GUID(ctypes.Structure):
    _fields_ = (
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    )


class _SIZE(ctypes.Structure):
    _fields_ = (("cx", ctypes.c_long), ("cy", ctypes.c_long))


class _BITMAP(ctypes.Structure):
    _fields_ = (
        ("bmType", ctypes.c_long),
        ("bmWidth", ctypes.c_long),
        ("bmHeight", ctypes.c_long),
        ("bmWidthBytes", ctypes.c_long),
        ("bmPlanes", ctypes.c_ushort),
        ("bmBitsPixel", ctypes.c_ushort),
        ("bmBits", ctypes.c_void_p),
    )


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = (
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", ctypes.c_ushort),
        ("biBitCount", ctypes.c_ushort),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    )


class _RGBQUAD(ctypes.Structure):
    _fields_ = (("rgbBlue", ctypes.c_ubyte), ("rgbGreen", ctypes.c_ubyte), ("rgbRed", ctypes.c_ubyte), ("rgbReserved", ctypes.c_ubyte))


class _BITMAPINFO(ctypes.Structure):
    _fields_ = (("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", _RGBQUAD * 1))


def _guid(value: str) -> _GUID:
    return _GUID.from_buffer_copy(uuid.UUID(value).bytes_le)


def _hbitmap_to_image(handle) -> Image.Image | None:
    gdi32 = ctypes.windll.gdi32
    bitmap = _BITMAP()
    if not gdi32.GetObjectW(handle, ctypes.sizeof(bitmap), ctypes.byref(bitmap)):
        return None
    width = int(bitmap.bmWidth)
    height = int(bitmap.bmHeight)
    if width <= 0 or height <= 0 or width * height > 4_194_304:
        return None
    header = _BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    header.biWidth = width
    header.biHeight = -height
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0
    info = _BITMAPINFO()
    info.bmiHeader = header
    buffer = ctypes.create_string_buffer(width * height * 4)
    dc = gdi32.CreateCompatibleDC(None)
    try:
        lines = gdi32.GetDIBits(dc, handle, 0, height, buffer, ctypes.byref(info), 0)
        if lines != height:
            return None
        return Image.frombytes("RGBA", (width, height), buffer.raw, "raw", "BGRA")
    finally:
        if dc:
            gdi32.DeleteDC(dc)


def windows_shell_thumbnail(path: Path, size: int) -> Image.Image | None:
    if os.name != "nt" or not Path(path).exists():
        return None
    ole32 = ctypes.windll.ole32
    shell32 = ctypes.windll.shell32
    initialized = ole32.CoInitialize(None) >= 0
    item = ctypes.c_void_p()
    iid = _guid("bcc18b79-ba16-442f-80c4-8a59c30c463b")
    try:
        shell32.SHCreateItemFromParsingName.argtypes = (ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))
        shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
        result = shell32.SHCreateItemFromParsingName(str(Path(path).resolve()), None, ctypes.byref(iid), ctypes.byref(item))
        if result < 0 or not item.value:
            return None
        vtable = ctypes.cast(item, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        get_image = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, _SIZE, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(vtable[3])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
        bitmap_handle = ctypes.c_void_p()
        try:
            result = get_image(item, _SIZE(size, size), 0x21, ctypes.byref(bitmap_handle))
            if result < 0 or not bitmap_handle.value:
                return None
            try:
                return _hbitmap_to_image(bitmap_handle)
            finally:
                ctypes.windll.gdi32.DeleteObject(bitmap_handle)
        finally:
            release(item)
    except Exception:
        return None
    finally:
        if initialized:
            ole32.CoUninitialize()


def decoy_name(seed: str, index: int) -> str:
    digest = hashlib.sha256(f"{seed}:{index}".encode("ascii")).hexdigest()
    letters = string.ascii_letters + string.digits
    return "".join(letters[int(digest[i : i + 2], 16) % len(letters)] for i in range(0, 18, 2))


def write_small_decoy_file(folder: Path, seed: str, index: int = 0) -> None:
    name = decoy_name(seed, index) + ".tmp"
    target = folder / name
    if not target.exists():
        target.touch()


def storage_bucket_dirs() -> list[Path]:
    return [
        DATA_ROOT / decoy_name("l1", i) / decoy_name(f"l2-{i}", j)
        for i in range(DECOY_TOP_LEVEL_COUNT)
        for j in range(DECOY_BUCKETS_PER_LEVEL)
    ]


def choose_storage_bucket(exclude: Path | None = None) -> Path:
    excluded = exclude.resolve() if exclude else None
    choices = storage_bucket_dirs()
    if excluded:
        choices = [bucket for bucket in choices if bucket != excluded]
    if not choices:
        raise RuntimeError("没有可用的保险柜存储目录。")
    bucket = secrets.choice(choices)
    bucket.mkdir(parents=True, exist_ok=True)
    return bucket


def set_record_storage_path(rec: dict, path: Path) -> None:
    resolved_root = DATA_ROOT.resolve()
    resolved_path = Path(path).resolve()
    try:
        relative = resolved_path.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("资料位置必须在保险柜数据目录内部。") from exc
    rec["stored_name"] = resolved_path.name
    rec["stored_relpath"] = relative.as_posix()


def record_storage_path(rec: dict, search: bool = True) -> Path:
    stored_name = rec.get("stored_name")
    if not stored_name:
        raise ValueError("资料记录缺少存储文件名。")

    relative = rec.get("stored_relpath")
    if relative:
        candidate = (DATA_ROOT / relative).resolve()
        try:
            candidate.relative_to(DATA_ROOT.resolve())
        except ValueError as exc:
            raise ValueError("资料记录包含无效存储路径。") from exc
        if candidate.exists():
            return candidate

    legacy = FILES_PATH / stored_name
    if legacy.exists():
        set_record_storage_path(rec, legacy)
        return legacy

    if search and DATA_ROOT.exists():
        for candidate in DATA_ROOT.rglob(stored_name):
            if candidate.is_file():
                set_record_storage_path(rec, candidate)
                return candidate

    return (DATA_ROOT / relative).resolve() if relative else legacy


def reconcile_record_locations(records: list[dict]) -> bool:
    changed = False
    for rec in records:
        previous = rec.get("stored_relpath")
        path = record_storage_path(rec)
        if path.exists() and path.parent.resolve() == FILES_PATH.resolve():
            target = choose_storage_bucket() / path.name
            path.replace(target)
            set_record_storage_path(rec, target)
        if rec.get("stored_relpath") != previous:
            changed = True
    return changed


def ensure_decoy_layout() -> None:
    DATA_ROOT.mkdir(exist_ok=True)
    marker = DATA_ROOT / ".layout_v2"
    if marker.exists() and marker.read_text(encoding="ascii", errors="ignore").strip() == "20x20":
        VAULT_DIR.mkdir(parents=True, exist_ok=True)
        return
    for i in range(DECOY_TOP_LEVEL_COUNT):
        level1 = DATA_ROOT / decoy_name("l1", i)
        level1.mkdir(exist_ok=True)
        for j in range(DECOY_BUCKETS_PER_LEVEL):
            level2 = level1 / decoy_name(f"l2-{i}", j)
            level2.mkdir(exist_ok=True)
            file_count = DECOY_FILES_PER_BUCKET + ((i + j) % 2)
            for k in range(file_count):
                write_small_decoy_file(level2, f"v2-{i}-{j}", k)
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    marker.write_text("20x20", encoding="ascii")


@dataclass
class Session:
    master_key: bytes
    unlock_method: str


def rounded_rectangle(canvas: Canvas, x1: float, y1: float, x2: float, y2: float, radius: float, **kwargs):
    radius = max(1, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class RoundedButton(Canvas):
    def __init__(self, master, **kwargs):
        self.text = kwargs.pop("text", "")
        self.command = kwargs.pop("command", None)
        self.fill = kwargs.pop("bg", TEAL)
        self.hover_fill = kwargs.pop("activebackground", self.fill)
        self.fg = kwargs.pop("fg", "#15201E" if self.fill == TEAL and TEAL == THEMES["dark"]["TEAL"] else "#FFFFFF")
        self.radius = kwargs.pop("radius", 10)
        self.font = kwargs.pop("font", ("Microsoft YaHei UI", 10, "bold"))
        self.outline = kwargs.pop("outline", "")
        self.dash = kwargs.pop("dash", "")
        self.icon = kwargs.pop("icon", None)
        self.rail = kwargs.pop("rail", False)
        self.trailing = kwargs.pop("trailing", "")
        self.tooltip = kwargs.pop("tooltip", None)
        self._tip_timer = None
        self._tip = None
        self._hovered = False
        width = kwargs.pop("width", 128)
        height = kwargs.pop("height", 38)
        parent_bg = master.cget("bg") if hasattr(master, "cget") else APP_BG
        super().__init__(
            master,
            width=width,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            borderwidth=0,
            cursor=kwargs.pop("cursor", "hand2"),
            takefocus=True,
        )
        self.bind("<Configure>", lambda _event: self.redraw())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<Destroy>", self._dismiss_tip)
        self.bind("<FocusIn>", lambda _event: self.redraw())
        self.bind("<FocusOut>", lambda _event: self.redraw())
        self.bind("<Button-1>", self._invoke)
        self.bind("<Return>", self._invoke)
        self.bind("<space>", self._invoke)
        self.redraw()

    def _invoke(self, _event=None) -> None:
        self._dismiss_tip()
        if self.command:
            self.command()

    def _enter(self, _event):
        self._hovered = True
        self.redraw()
        if self.tooltip:
            self._tip_timer = self.after(450, self._show_tip)

    def _leave(self, _event):
        self._hovered = False
        self._dismiss_tip()
        self.redraw()

    def _show_tip(self):
        self._tip_timer = None
        if not self._hovered or (self.rail and self.winfo_width() >= 110):
            return
        self._tip = Toplevel(self)
        self._tip.overrideredirect(True)
        x = self.winfo_rootx() + (self.winfo_width() + 4 if self.rail else 0)
        y = self.winfo_rooty() + (4 if self.rail else self.winfo_height() + 4)
        self._tip.geometry(f"+{x}+{y}")
        Label(self._tip, text=self.tooltip, bg=SURFACE_SOFT, fg=TEXT, padx=9, pady=5,
              highlightthickness=1, highlightbackground=BORDER).pack()

    def _dismiss_tip(self, _event=None):
        if self._tip_timer is not None:
            self.after_cancel(self._tip_timer)
            self._tip_timer = None
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def redraw(self, fill: str | None = None) -> None:
        self.delete("all")
        width = max(2, self.winfo_width())
        height = max(2, self.winfo_height())
        background = fill or (self.hover_fill if self._hovered else self.fill)
        outline = TEAL if self.focus_get() is self else self.outline
        rounded_rectangle(self, 1, 1, width - 1, height - 1, self.radius,
                          fill=background, outline=outline, dash=self.dash)
        if self.icon:
            x = 18 if self.rail or self.text else width / 2
            self.create_text(x, height / 2, text=self.icon, fill=self.fg, font=("Segoe MDL2 Assets", 12))
        if self.text and (not self.rail or width >= 110):
            x = 36 if self.icon else width / 2
            self.create_text(x, height / 2, text=self.text, fill=self.fg, font=self.font,
                             anchor="w" if self.icon else "center")
            if self.rail and self.trailing:
                self.create_text(width-10, height/2, text=self.trailing, anchor="e", fill=MUTED,
                                 font=("Microsoft YaHei UI", 8))

    def set_text(self, text: str) -> None:
        self.text = text
        self.redraw()


class RoundedPanel(Canvas):
    def __init__(self, master, *, fill: str = SURFACE, border: str = BORDER, radius: int = 18, **kwargs):
        parent_bg = master.cget("bg") if hasattr(master, "cget") else APP_BG
        super().__init__(master, bg=parent_bg, highlightthickness=0, borderwidth=0, **kwargs)
        self.fill = fill
        self.border = border
        self.radius = radius
        self.content = Frame(self, bg=fill)
        self._window = self.create_window(3, 3, window=self.content, anchor="nw")
        self.bind("<Configure>", self._redraw)

    def _redraw(self, _event=None) -> None:
        width = max(8, self.winfo_width())
        height = max(8, self.winfo_height())
        self.delete("panel")
        rounded_rectangle(
            self,
            1,
            1,
            width - 1,
            height - 1,
            self.radius,
            fill=self.fill,
            outline=self.border,
            width=1,
            tags="panel",
        )
        self.tag_lower("panel")
        self.coords(self._window, 3, 3)
        self.itemconfigure(self._window, width=max(1, width - 6), height=max(1, height - 6))


class CheckBox(Canvas):
    def __init__(self, master, checked: bool, command, bg: str = SURFACE, size: int = 20):
        super().__init__(master, width=size, height=size, bg=bg, highlightthickness=0, cursor="hand2")
        self.checked = checked
        self.command = command
        self.size = size
        self.bind("<Button-1>", self._invoke)
        self.redraw()

    def _invoke(self, _event=None) -> str:
        self.command()
        return "break"

    def redraw(self) -> None:
        self.delete("all")
        pad = 2
        fill = TEAL if self.checked else self.cget("bg")
        outline = TEAL if self.checked else "#9AA8A5"
        rounded_rectangle(self, pad, pad, self.size - pad, self.size - pad, 4, fill=fill, outline=outline, width=1)
        if self.checked:
            self.create_line(6, 10, 9, 14, 15, 6, fill=SURFACE, width=2, capstyle="round", joinstyle="round")


@lru_cache(maxsize=2)
def _emblem_master(theme: str) -> Image.Image:
    # Draw at a fixed master resolution; the login seal and the toolbar mark share the same geometry.
    n = 320
    art = Image.new("RGBA", (n, n))
    mask = Image.new("L", art.size)
    ImageDraw.Draw(mask).rounded_rectangle((8, 6, 311, 309), radius=49, fill=255)
    metal = Image.new("RGBA", art.size)
    pixels = metal.load()
    stops = ((0, 221), (0.22, 115), (0.42, 177), (0.60, 93), (0.80, 63), (1, 148))
    for y in range(n):
        for x in range(n):
            t = (x * 0.37 + y * 0.63) / (n - 1)
            for (a, lo), (b, hi) in zip(stops, stops[1:]):
                if t <= b:
                    tone = round(lo + (hi - lo) * (t - a) / (b - a))
                    break
            grain = ((x * 7 + y * 31 + (x // 18) * 13) % 9) - 4
            v = max(0, min(247, tone + grain))
            pixels[x, y] = (v, v + 2, v + 3, 255)
    art.paste(metal, mask=mask)
    d = ImageDraw.Draw(art)
    for inset, radius, color, line in ((8, 49, "#C6CBCA", 2), (16, 45, "#404547", 2),
                                       (23, 36, "#232728", 4), (28, 33, "#A4AAA8", 2)):
        d.rounded_rectangle((inset, inset-1, n-inset-1, n-inset-4), radius, outline=color, width=line)
    for mirror in (False, True):
        def points(seq):
            return [(319-x if mirror else x, y) for x, y in seq]
        edge = [(154, 39), (76, 39), (43, 72), (43, 249), (73, 279), (154, 279)]
        d.line(points(edge), fill="#424748", width=4)
        d.line(points([(x+2, y+2) for x,y in edge]), fill="#AFB3B2", width=1)
        h = [(95,88),(120,88),(120,139),(154,139),(159,150),(159,176),(120,176),(120,225),(95,225)]
        d.polygon(points([(x+2,y+4) for x,y in h]), fill="#323738")
        d.polygon(points(h), fill="#C2C7C5", outline="#E7EAE8", width=2)
        for x in (59, 63, 67):
            d.line(points([(x,153),(x,166)]), fill="#53595A", width=2)
    d.rectangle((157,7,162,308), fill="#242929")
    d.line((156,11,156,304), fill="#E1E5E1", width=2)
    for y in range(79, 239):
        k = (1 - abs(y - 159) / 80) ** 2
        d.line((159,y,161,y), fill=(int(57+113*k),int(73+171*k),int(69+140*k)))
    if theme == "light":
        d.rounded_rectangle((8,6,311,309), 49, outline="#666E6D", width=2)
    return art


@lru_cache(maxsize=12)
def vault_emblem(size: int, theme: str) -> Image.Image:
    return _emblem_master(theme).resize((size, size), Image.Resampling.LANCZOS)


class SafeIcon(Canvas):
    def __init__(self, master, size: int = 46, bg: str = SURFACE):
        super().__init__(master, width=size, height=size, bg=bg, highlightthickness=0)
        self.photo = ImageTk.PhotoImage(vault_emblem(size, "dark" if SURFACE == THEMES["dark"]["SURFACE"] else "light"))
        self.create_image(size/2, size/2, image=self.photo)


class FileIcon(Canvas):
    COLORS = {
        "文档": "#4B83E8",
        "图片": "#42B97C",
        "视频": "#6379C9",
        "音频": "#8B61D8",
        "压缩包": "#E5A620",
        "其他": "#89938F",
    }

    def __init__(self, master, rec: dict, size: int = 48, bg: str = SURFACE, photo=None):
        super().__init__(master, width=size, height=size, bg=bg, highlightthickness=0)
        if photo is not None:
            self.photo = photo
            self.create_image(size / 2, size / 2, image=photo)
            return
        category = record_category(rec)
        color = self.COLORS.get(category, self.COLORS["其他"])
        margin = max(3, size // 10)
        rounded_rectangle(self, margin, margin, size - margin, size - margin, max(5, size // 7), fill=color, outline="")
        extension = rec.get("file_type") or file_type_for(Path(rec.get("name", "")))
        label = str(extension)[:4].upper()
        font_size = max(7, min(12, size // 5))
        self.create_text(size / 2, size / 2, text=label, fill="#FFFFFF", font=("Microsoft YaHei UI", font_size, "bold"))

class VaultApp:
    def __init__(self) -> None:
        self.root = Tk()
        self.root.title(APP_NAME)
        self.root.geometry("1280x820")
        self.root.minsize(1080, 680)
        self.root.configure(bg=APP_BG)
        self.root.protocol("WM_DELETE_WINDOW", self.close_app)

        self.session: Session | None = None
        self.config: dict = {}
        self.records: list[dict] = []
        self.history: list[dict] = []
        self.pending_history: list[dict] = []
        self.last_activity = time.time()
        self.selected_id: str | None = None
        self.checked_ids: set[str] = set()
        self.current_category = "全部文件"
        self.view_mode = "列表"
        self.history_filter = "全部"
        self.sidebar_visible = True
        self.detail_visible = True
        self.search_query = ""
        self.key_revealed = False
        self.scroll_positions: dict[tuple[str, str], float] = {}
        self._preview_cache: dict[tuple[str, int], Image.Image] = {}
        self._thumbnail_cache: dict[tuple[str, int], object] = {}
        self._thumbnail_jobs: set[tuple[str, int]] = set()
        self._thumbnail_results = queue.Queue()
        self._thumbnail_epoch = 0
        self._preview_disk_lock = threading.Lock()
        self._open_results = queue.Queue()
        self._open_in_progress = False
        self._transfer_active = False
        self._thumbnail_pending = queue.Queue()
        self._thumbnail_refresh_scheduled = False
        self._thumbnail_changed_ids = set()
        for _ in range(2):
            threading.Thread(target=self.thumbnail_worker, daemon=True).start()
        self._tree_images: dict[str, object] = {}
        self._drop_wndproc = None
        self._drop_old_proc = None
        self._drop_hwnd = None

        self.root.bind_all("<Button>", self.bump_activity)
        self.root.bind_all("<Key>", self.bump_activity)

        self.ensure_dirs()
        self.load_config()
        self.theme_preference = self.config.get("theme", "dark")
        self.theme = vault_settings.resolve_theme(self.theme_preference)
        apply_theme_palette(self.theme)
        self._window_icon = ImageTk.PhotoImage(vault_emblem(48, self.theme))
        self.root.iconphoto(True, self._window_icon)
        self.root.configure(bg=APP_BG)
        self.pending_history.append(self.make_history_entry("软件打开", result="成功"))
        self.show_initial_screen()
        self.enable_windows_drop()
        self.root.after(15000, self.auto_lock_tick)
        self.root.after(150, self.poll_thumbnail_results)
        self.root.after(100, self.poll_open_results)
        self.root.after(2000, self.poll_system_theme)

    def ensure_dirs(self) -> None:
        ensure_decoy_layout()
        self.migrate_legacy_data()
        VAULT_DIR.mkdir(parents=True, exist_ok=True)
        FILES_PATH.mkdir(exist_ok=True)
        TEMP_PATH.mkdir(exist_ok=True)
        self.cleanup_delete_staging()

    def cleanup_delete_staging(self) -> bool:
        staging_root = VAULT_DIR / "delete_staging"
        if not staging_root.exists():
            return True
        try:
            shutil.rmtree(staging_root)
            return True
        except OSError:
            return False

    def migrate_legacy_data(self) -> None:
        legacy_dir = ROOT_DIR / OLD_DATA_DIR_NAME
        if not legacy_dir.exists() or not legacy_dir.is_dir():
            return
        if CONFIG_PATH.exists() or any(VAULT_DIR.iterdir()):
            return
        VAULT_DIR.mkdir(parents=True, exist_ok=True)
        for child in legacy_dir.iterdir():
            target = VAULT_DIR / child.name
            if target.exists():
                continue
            shutil.move(str(child), str(target))
        try:
            legacy_dir.rmdir()
        except OSError:
            pass

    def load_config(self) -> None:
        if CONFIG_PATH.exists():
            config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(config, dict) or (RECORDS_PATH.exists() and not config.get("initialized")):
                raise ValueError("配置文件无效，已停止打开，原有资料未被覆盖。")
            self.config = config
        else:
            if RECORDS_PATH.exists():
                raise ValueError("资料清单存在，但找不到保险柜配置。请检查位置或恢复完整备份。")
            self.config = {}

    def save_config(self) -> None:
        atomic_write_text(CONFIG_PATH, json.dumps(self.config, ensure_ascii=False, indent=2))

    def set_theme_preference(self, preference: str) -> None:
        if preference not in ("light", "dark", "system"):
            return
        self.theme_preference = preference
        self.config["theme"] = preference
        self.save_config()
        self.repaint_theme()

    def repaint_theme(self):
        self.theme = vault_settings.resolve_theme(self.theme_preference)
        apply_theme_palette(self.theme)
        self.key_revealed = False
        self._preview_cache.clear()
        self._thumbnail_cache.clear()
        if self.session:
            self.capture_scroll_position()
            self.show_main_screen()
        else:
            self.show_initial_screen()

    def poll_system_theme(self):
        try:
            if (self.theme_preference == "system" and not self._transfer_active
                    and self.session and self.root.grab_current() is None
                    and vault_settings.resolve_theme("system") != self.theme):
                self.repaint_theme()
        finally:
            self.root.after(2000, self.poll_system_theme)

    def style_title_bar(self):
        if sys.platform != "win32":
            return
        try:
            hwnd = ctypes.c_void_p(ctypes.windll.user32.GetParent(self.root.winfo_id()))
            dark = ctypes.c_int(self.theme == "dark")
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        except (AttributeError, OSError):
            pass

    def toggle_theme(self) -> None:
        self.set_theme_preference("dark" if self.theme == "light" else "light")

    def make_history_entry(self, action: str, file_name: str | None = None, result: str = "成功", detail: str | None = None) -> dict:
        entry = {"time": now_text(), "action": action, "result": result}
        if file_name:
            entry["file_name"] = file_name
        if detail:
            entry["detail"] = detail
        return entry

    def add_history(self, action: str, file_name: str | None = None, result: str = "成功", detail: str | None = None, save: bool = True) -> None:
        entry = self.make_history_entry(action, file_name, result, detail)
        if self.session:
            if not hasattr(self, "history"):
                self.history = []
            self.history.append(entry)
            if save:
                self.save_records()
        else:
            if not hasattr(self, "pending_history"):
                self.pending_history = []
            self.pending_history.append(entry)

    def current_one_time_key(self) -> str | None:
        if not self.session or self.session.unlock_method != "主密码":
            return None
        item = self.config.get("one_time") or {}
        if not item.get("valid") or not item.get("display"):
            return None
        try:
            plain = decrypt_bytes(self.session.master_key, item["display"], "one-time-display")
            return plain.decode("ascii")
        except Exception:
            return None

    def clear(self) -> None:
        for child in self.root.winfo_children():
            child.destroy()

    def bump_activity(self, _event=None) -> None:
        self.last_activity = time.time()

    def enable_windows_drop(self) -> None:
        if os.name != "nt":
            return
        try:
            self.root.update_idletasks()
            hwnd = self.root.winfo_id()
            user32 = ctypes.windll.user32
            shell32 = ctypes.windll.shell32
            wndproc_type = ctypes.WINFUNCTYPE(
                ctypes.c_ssize_t,
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_size_t,
                ctypes.c_ssize_t,
            )
            user32.SetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
            user32.SetWindowLongPtrW.restype = ctypes.c_void_p
            user32.CallWindowProcW.argtypes = (
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_size_t,
                ctypes.c_ssize_t,
            )
            user32.CallWindowProcW.restype = ctypes.c_ssize_t
            shell32.DragAcceptFiles.argtypes = (ctypes.c_void_p, ctypes.c_bool)
            shell32.DragQueryFileW.argtypes = (
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_wchar_p,
                ctypes.c_uint,
            )
            shell32.DragFinish.argtypes = (ctypes.c_void_p,)

            def window_proc(window, message, wparam, lparam):
                if message == 0x0233:
                    paths: list[Path] = []
                    try:
                        count = shell32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                        for index in range(count):
                            length = shell32.DragQueryFileW(wparam, index, None, 0)
                            buffer = ctypes.create_unicode_buffer(length + 1)
                            shell32.DragQueryFileW(wparam, index, buffer, length + 1)
                            paths.append(Path(buffer.value))
                    finally:
                        shell32.DragFinish(wparam)
                    if paths:
                        self.root.after(0, lambda dropped=paths: self.handle_drop_paths(dropped))
                    return 0
                return user32.CallWindowProcW(self._drop_old_proc, window, message, wparam, lparam)

            self._drop_hwnd = hwnd
            self._drop_wndproc = wndproc_type(window_proc)
            old_proc = user32.SetWindowLongPtrW(hwnd, -4, self._drop_wndproc)
            if not old_proc:
                self._drop_wndproc = None
                self._drop_hwnd = None
                return
            self._drop_old_proc = old_proc
            shell32.DragAcceptFiles(hwnd, True)
        except Exception:
            self._drop_wndproc = None
            self._drop_old_proc = None
            self._drop_hwnd = None

    def disable_windows_drop(self) -> None:
        if os.name != "nt" or not self._drop_hwnd:
            return
        try:
            ctypes.windll.shell32.DragAcceptFiles(self._drop_hwnd, False)
            if self._drop_old_proc:
                ctypes.windll.user32.SetWindowLongPtrW(self._drop_hwnd, -4, self._drop_old_proc)
        except Exception:
            pass
        self._drop_wndproc = None
        self._drop_old_proc = None
        self._drop_hwnd = None

    def handle_drop_paths(self, paths: list[Path]) -> None:
        if self._transfer_active or self.root.grab_current():
            return
        if not self.session:
            messagebox.showwarning(APP_NAME, "请先解锁保险柜，再拖入资料。")
            return
        vault_transfers.start_import(self, paths)

    def show_initial_screen(self) -> None:
        if not self.config.get("initialized"):
            self.show_setup_screen()
        else:
            self.show_locked_screen()

    def vault_front(self, subtitle: str, setup: bool = False) -> Frame:
        self.clear()
        self.root.after_idle(self.style_title_bar)
        dark = self.theme == "dark"
        plate = "#272A2C" if dark else "#DEE2E1"
        groove, rim = ("#171A1B", "#4B5050") if dark else ("#ACB3B1", "#F6F8F7")
        canvas = Canvas(self.root, bg=plate, highlightthickness=0, borderwidth=0)
        canvas.pack(fill=BOTH, expand=True)
        form = Frame(canvas, bg=plate)
        emblem_size = 128 if setup else 208
        emblem = ImageTk.PhotoImage(vault_emblem(emblem_size, self.theme))
        canvas.emblem = emblem
        seal = canvas.create_image(0, 0, image=emblem)
        name = canvas.create_text(0, 0, text=APP_NAME, fill=TEXT, font=("Microsoft YaHei UI", 30, "bold"))
        state = canvas.create_text(0, 0, text=subtitle, fill=MUTED, font=("Microsoft YaHei UI", 11))
        window = canvas.create_window(0, 0, window=form, width=360, anchor="n")

        def arrange(_event=None):
            w, h = canvas.winfo_width(), canvas.winfo_height()
            if min(w, h) < 4:
                return
            cx = w // 2
            fh = form.winfo_reqheight()
            top = max(15, (h - emblem_size - 124 - fh) // 2)
            text_y = top + emblem_size + 40
            form_y = text_y + 80
            canvas.delete("engraving")
            def line(*coords, color):
                canvas.create_line(*coords, fill=color, tags="engraving")
            inset = max(16, w // 22)
            for x, sign in ((inset, 1), (w-inset, -1)):
                for off, color in ((0, groove), (2, rim)):
                    a = x + sign*off
                    line(a, 0, a, 30, a+sign*23, 53, a+sign*23, h-53,
                         a, h-30, a, h, color=color)
            for a, b in ((0, top+5), (form_y+fh+14, h)):
                if b > a:
                    line(cx-1, a, cx-1, b, color=groove)
                    line(cx+1, a, cx+1, b, color=rim)
            canvas.tag_lower("engraving")
            canvas.coords(seal, cx, top+emblem_size//2)
            canvas.coords(name, cx, text_y)
            canvas.coords(state, cx, text_y+42)
            canvas.coords(window, cx, form_y)

        canvas.bind("<Configure>", arrange)
        form.bind("<Configure>", arrange)
        return form

    def show_setup_screen(self) -> None:
        body = self.vault_front("第一次使用 · 创建保险柜", setup=True)
        Label(body, text="设置主密码", fg=TEXT, bg=body.cget("bg"), font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w")
        p1 = Entry(
            body,
            show="*",
            width=36,
            font=("Microsoft YaHei UI", 13),
            bg=SURFACE_SOFT,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        p1.pack(pady=(8, 16), ipady=10)
        Label(body, text="再次输入主密码", fg=TEXT, bg=body.cget("bg"), font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w")
        p2 = Entry(
            body,
            show="*",
            width=36,
            font=("Microsoft YaHei UI", 13),
            bg=SURFACE_SOFT,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        p2.pack(pady=(8, 14), ipady=10)
        Message(
            body,
            text="主密码请自己保存。一次性密钥只能使用一次，用后自动失效；忘记主密码且没有有效密钥时，保险柜无法恢复。",
            width=430,
            fg=MUTED,
            bg=body.cget("bg"),
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(0, 18))

        def submit() -> None:
            password = p1.get()
            if len(password) < 6:
                messagebox.showwarning(APP_NAME, "主密码至少6位。")
                return
            if password != p2.get():
                messagebox.showwarning(APP_NAME, "两次输入的主密码不一致。")
                return
            self.initialize_vault(password)

        RoundedButton(body, text="创建 H保险柜", height=42, bg=TEAL, activebackground=PRIMARY_HOVER, command=submit).pack(fill=X)
        p2.bind("<Return>", lambda _event: submit())
        p1.focus_set()

    def initialize_vault(self, password: str) -> None:
        master_key = secrets.token_bytes(32)
        salt = secrets.token_bytes(16)
        password_key = derive_key(password, salt)
        one_time = make_one_time_key()
        one_salt = secrets.token_bytes(16)
        one_key = derive_key(one_time, one_salt)

        self.config = {
            "initialized": True,
            "theme": self.theme_preference,
            "created_at": now_text(),
            "password_salt": b64(salt),
            "password_wrap": encrypt_bytes(password_key, master_key, "wrap-master"),
            "one_time": {
                "valid": True,
                "created_at": now_text(),
                "salt": b64(one_salt),
                "wrap": encrypt_bytes(one_key, master_key, "wrap-master"),
                "display": encrypt_bytes(master_key, one_time.encode("ascii"), "one-time-display"),
            },
        }
        self.save_config()
        self.records = []
        self.session = Session(master_key, "主密码")
        self.save_records()
        self.confirm_new_key(one_time, first_time=True)
        self.show_main_screen()

    def confirm_new_key(self, key_text: str, first_time: bool = False) -> None:
        title = "请保存一次性密钥" if first_time else "新一次性密钥"
        win = Toplevel(self.root)
        win.title(title)
        win.geometry("560x380")
        win.resizable(False, False)
        win.configure(bg=APP_BG)
        win.transient(self.root)
        win.grab_set()

        card = Frame(win, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill=BOTH, expand=True, padx=14, pady=14)
        Label(card, text=title, fg=TEXT, bg=SURFACE, font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w", padx=24, pady=(22, 6))
        Message(
            card,
            text="这组密钥只能使用一次，可以临时给别人解锁一次。请复制并自行保存，再在下方输入完成二次确认。",
            width=490,
            fg=MUTED,
            bg=SURFACE,
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", padx=24, pady=(0, 12))

        key_row = Frame(card, bg=SURFACE)
        key_row.pack(fill=X, padx=24)
        key_label = Label(
            key_row,
            text=key_text,
            fg=TEXT,
            bg=SURFACE_SOFT,
            font=("Consolas", 15, "bold"),
            padx=12,
            pady=11,
            anchor="w",
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        key_label.pack(side=LEFT, fill=X, expand=True)
        revealed = {"value": True}

        def toggle_key() -> None:
            revealed["value"] = not revealed["value"]
            key_label.config(text=key_text if revealed["value"] else "•••• •••• •••• •••• ••••")
            toggle_button.set_text("隐藏" if revealed["value"] else "显示")

        def copy_key() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(key_text)
            self.root.update()
            copy_status.config(text="已复制")

        toggle_button = RoundedButton(
            key_row,
            text="隐藏",
            width=58,
            height=38,
            bg=TEAL_SOFT,
            fg=TEAL_DARK,
            activebackground=ACCENT_HOVER,
            command=toggle_key,
        )
        toggle_button.pack(side=LEFT, padx=(6, 0))
        RoundedButton(
            key_row,
            text="复制",
            width=58,
            height=38,
            bg=SURFACE_SOFT,
            fg=TEXT,
            activebackground=NEUTRAL_HOVER,
            command=copy_key,
        ).pack(side=LEFT, padx=(6, 0))
        copy_status = Label(card, text="", fg=TEAL, bg=SURFACE, font=("Microsoft YaHei UI", 8))
        copy_status.pack(anchor="e", padx=24, pady=(3, 0))

        Label(card, text="再次输入密钥确认", fg=TEXT, bg=SURFACE, font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", padx=24, pady=(8, 5))
        confirm = Entry(
            card,
            width=32,
            font=("Consolas", 13),
            bg=SURFACE_SOFT,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        confirm.pack(anchor="w", padx=24, ipady=8)

        def done() -> None:
            if confirm.get().strip().upper() != key_text:
                messagebox.showwarning(APP_NAME, "确认密钥不一致，请重新输入。", parent=win)
                return
            win.destroy()

        RoundedButton(card, text="我已保存", width=130, height=40, bg=TEAL, activebackground=PRIMARY_HOVER, command=done).pack(anchor="w", padx=24, pady=18)
        confirm.focus_set()
        self.root.wait_window(win)

    def try_password_unlock(self, password: str) -> Session | None:
        try:
            key = derive_key(password, unb64(self.config["password_salt"]))
            master = decrypt_bytes(key, self.config["password_wrap"], "wrap-master")
            return Session(master, "主密码")
        except Exception:
            return None

    def try_one_time_unlock(self, code: str) -> Session | None:
        item = self.config.get("one_time") or {}
        if not item.get("valid"):
            return None
        try:
            key = derive_key(code.strip().upper(), unb64(item["salt"]))
            master = decrypt_bytes(key, item["wrap"], "wrap-master")
            item["valid"] = False
            item["used_at"] = now_text()
            self.config["one_time"] = item
            self.save_config()
            return Session(master, "一次性密钥")
        except Exception:
            return None

    def show_locked_screen(self) -> None:
        self.search_query = ""
        cleanup_warning = ""
        try:
            self.cleanup_temp(strict=True)
        except RuntimeError as exc:
            cleanup_warning = str(exc)
        self.session = None
        self.records = []
        self.selected_id = None
        self.checked_ids.clear()
        self._thumbnail_epoch += 1
        self.current_category = "全部文件"
        self._icon_rows = {}
        self._grid_items = {}
        self._list_records = self._grid_records = []
        self.history = []
        self._row_signatures = {}
        self._thumbnail_jobs.clear()
        self._preview_cache.clear()
        self._thumbnail_cache.clear()
        self._thumbnail_changed_ids.clear()
        self._tree_images.clear()
        self.key_revealed = False
        body = self.vault_front("已上锁")
        plate = body.cget("bg")
        if cleanup_warning:
            Label(body, text=cleanup_warning, fg=DANGER, bg=DANGER_SOFT, font=("Microsoft YaHei UI", 9),
                  wraplength=330, justify="left", padx=8, pady=4).pack(fill=X, pady=(0, 6))
        field = Frame(body, bg=SURFACE_SOFT, highlightbackground=BORDER, highlightthickness=1)
        field.pack(fill=X)
        Label(field, text="\ue8d7", font=("Segoe MDL2 Assets", 12), bg=SURFACE_SOFT, fg=MUTED).pack(side=LEFT, padx=10)
        key_mode = False
        revealed = False
        secret = Entry(field, show="•", width=12, bg=SURFACE_SOFT, fg=TEXT, insertbackground=TEXT,
                       font=("Microsoft YaHei UI", 12), relief="flat", highlightthickness=0)
        secret.pack(side=LEFT, fill=X, expand=True, ipady=8)
        hint = Label(field, text="输入主密码", fg=MUTED, bg=SURFACE_SOFT, font=("Microsoft YaHei UI", 11), cursor="xterm")
        def update_hint(*_args):
            if secret.get():
                hint.place_forget()
            else:
                hint.place(in_=secret, x=2, rely=0.5, anchor="w")
        value_var = StringVar(master=field)
        secret.configure(textvariable=value_var)
        value_var.trace_add("write", update_hint)
        hint.bind("<Button-1>", lambda _e: secret.focus_set())
        update_hint()
        def toggle_reveal():
            nonlocal revealed
            revealed = not revealed
            secret.configure(show="" if revealed else "•")
            eye.icon = "\ued1a" if revealed else "\ue7b3"
            eye.redraw()
            secret.focus_set()
        eye = RoundedButton(field, icon="\ue7b3", tooltip="显示或隐藏输入", width=40, height=36, bg=SURFACE_SOFT,
                            activebackground=NEUTRAL_HOVER, fg=MUTED, command=toggle_reveal)
        eye.pack(side=RIGHT)
        secret.bind("<FocusIn>", lambda _e: field.configure(highlightbackground=TEAL_DARK))
        secret.bind("<FocusOut>", lambda _e: field.configure(highlightbackground=BORDER))
        status = Label(body, text="", fg=DANGER, bg=plate, font=("Microsoft YaHei UI", 9))
        def switch_mode():
            nonlocal key_mode
            key_mode = not key_mode
            if revealed:
                toggle_reveal()
            secret.delete(0, END)
            hint.configure(text="输入20位一次性密钥" if key_mode else "输入主密码")
            switch.set_text("使用主密码" if key_mode else "使用一次性密钥")
            status.pack_forget()
            secret.focus_set()

        def unlock() -> None:
            value = secret.get()
            if not value.strip():
                return
            session = self.try_one_time_unlock(value) if key_mode else self.try_password_unlock(value)
            if not session and not key_mode and len(value.strip()) == 20:
                session = self.try_one_time_unlock(value)
            if not session:
                self.add_history("解锁", result="失败", detail="密码或一次性密钥不正确")
                status.config(text="密码或一次性密钥不正确。")
                status.pack(before=submit_button, anchor="w", pady=(4, 0))
                return
            self.session = session
            if self.load_records() is False:
                self.session = None
                return
            self.history.extend(self.pending_history)
            self.pending_history.clear()
            self.add_history("解锁", result="成功", detail=session.unlock_method)
            self.last_activity = time.time()
            self.show_main_screen()

        secret.bind("<Return>", lambda _event: unlock())
        submit_button = RoundedButton(body, text="解锁", height=42, radius=7, bg=TEAL, activebackground=PRIMARY_HOVER, command=unlock)
        submit_button.pack(fill=X, pady=(12, 6))
        switch = RoundedButton(body, text="使用一次性密钥", height=32, radius=6, bg=plate, fg=MUTED,
                               activebackground=NEUTRAL_HOVER, command=switch_mode)
        switch.pack(anchor="center")
        secret.focus_set()

    def load_records(self) -> bool:
        if not self.session or not RECORDS_PATH.exists():
            self.records = []
            if self.session and self.config.get("initialized"):
                messagebox.showerror(APP_NAME, "未找到文件清单。请检查数据目录或恢复备份，本次不会写入新的清单。")
                return False
            return True
        try:
            box = json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
            plain = decrypt_bytes(self.session.master_key, box, "records")
            payload = json.loads(plain.decode("utf-8"))
            if isinstance(payload, list):
                self.records = payload
                self.history = []
            else:
                self.records = payload.get("records", [])
                self.history = payload.get("history", [])
            if reconcile_record_locations(self.records):
                self.save_records()
            return True
        except Exception:
            messagebox.showerror(APP_NAME, "打开记录失败，数据可能损坏。")
            self.records = []
            self.history = []
            return False

    def save_records(self) -> None:
        if not self.session:
            return
        payload = {"version": 2, "records": self.records, "history": getattr(self, "history", [])}
        plain = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        box = encrypt_bytes(self.session.master_key, plain, "records")
        atomic_write_text(RECORDS_PATH, json.dumps(box, ensure_ascii=False))

    def show_main_screen(self) -> None:
        if not self.session:
            self.show_locked_screen()
            return
        self.clear()
        self.theme = vault_settings.resolve_theme(self.theme_preference)
        apply_theme_palette(self.theme)
        self.root.after_idle(self.style_title_bar)
        self.root.configure(bg=APP_BG)
        self.configure_file_table_style()
        primary_bg, primary_fg, primary_hover = (
            (TEAL_DARK, "#121D1B", "#96E0D5") if self.theme == "dark"
            else (TEAL_DARK, "#FFFFFF", PRIMARY_HOVER)
        )

        shell = Frame(self.root, bg=APP_BG)
        shell.pack(fill=BOTH, expand=True)
        top = Frame(shell, bg=SURFACE, height=58)
        top.pack(fill=X)
        top.pack_propagate(False)
        SafeIcon(top, 34, SURFACE).pack(side=LEFT, padx=(14, 8))
        Label(top, text=APP_NAME, fg=TEXT, bg=SURFACE,
              font=("Microsoft YaHei UI", 14, "bold")).pack(side=LEFT)
        Label(top, text=f" 已解锁 · {self.session.unlock_method} ", fg=TEAL_DARK, bg=TEAL_SOFT,
              padx=6, pady=3, font=("Microsoft YaHei UI", 9)).pack(side=LEFT, padx=12)

        RoundedButton(top, text="立即上锁", icon="\ue72e", width=112, height=34, radius=8,
                      bg=primary_bg, fg=primary_fg, activebackground=primary_hover, command=self.lock_now
                      ).pack(side=RIGHT, padx=(8, 14))

        body = Frame(shell, bg=BORDER)
        body.pack(fill=BOTH, expand=True, pady=(1, 0))
        self.build_sidebar(body)
        self.build_detail_drawer(body)
        self.center = Frame(body, bg=APP_BG)
        self.center.pack(side=LEFT, fill=BOTH, expand=True)
        center = self.files_page = Frame(self.center, bg=APP_BG)
        self.extra_page = None
        self.file_tree = self.icon_canvas = None
        self._rendered_view = None

        toolbar = Frame(center, bg=APP_BG)
        toolbar.pack(fill=X, padx=14, pady=(12, 8))
        self.category_title = Label(toolbar, text=self.current_category, fg=TEXT, bg=APP_BG,
                                    font=("Microsoft YaHei UI", 14, "bold"))
        self.category_title.pack(side=LEFT, padx=(0, 12))
        RoundedButton(toolbar, text="导入文件", icon="\ue898", width=99, height=34, radius=8,
                      bg=primary_bg, fg=primary_fg, activebackground=primary_hover, command=self.import_files
                      ).pack(side=RIGHT, padx=(8, 0))
        view_group = Frame(toolbar, bg=SURFACE_SOFT)
        view_group.pack(side=RIGHT, padx=(8, 0))
        self.list_toggle = RoundedButton(view_group, icon="\ue8fd", tooltip="列表", width=34, height=34, radius=7,
                      bg=TEAL_SOFT if self.view_mode == "列表" else SURFACE_SOFT,
                      fg=TEAL_DARK if self.view_mode == "列表" else MUTED, activebackground=ACCENT_HOVER,
                      command=lambda: self.set_view_mode("列表"))
        self.list_toggle.pack(side=LEFT)
        grid_toggle = RoundedButton(
            view_group, icon="\ue80a", tooltip="图标视图和尺寸", width=34, height=34, radius=7,
            bg=TEAL_SOFT if self.view_mode != "列表" else SURFACE_SOFT,
            fg=TEAL_DARK if self.view_mode != "列表" else MUTED, activebackground=ACCENT_HOVER,
            command=lambda: self.show_view_menu(grid_toggle),
        )
        grid_toggle.pack(side=LEFT)
        self.grid_toggle = grid_toggle
        self.build_file_search(toolbar)

        footer = Frame(center, bg=APP_BG)
        footer.pack(side="bottom", fill=X, padx=14, pady=(8, 12))
        RoundedButton(footer, text="拖入文件", height=42, radius=8, bg=DROP_BG, fg=TEAL_DARK,
                      outline=DROP_BORDER, dash=(4, 3),
                      activebackground=ACCENT_HOVER, command=self.import_files).pack(fill=X)
        footer_status = Frame(footer, bg=APP_BG)
        footer_status.pack(fill=X, pady=(5, 0))
        self.count_label = Label(footer_status, text="", fg=MUTED, bg=APP_BG,
                                 font=("Microsoft YaHei UI", 8))
        self.count_label.pack(side=LEFT)
        self.select_all_button = RoundedButton(footer_status, text="全选 / 取消", width=90, height=24, radius=6,
                                              bg=SURFACE_SOFT, fg=TEXT, activebackground=NEUTRAL_HOVER,
                                              command=self.toggle_check_all_visible)
        self.file_view_host = Frame(center, bg=APP_BG)
        self.file_view_host.pack(fill=BOTH, expand=True, padx=14)
        self.batch_bar = Frame(center, bg=TEAL_SOFT)
        self.batch_label = Label(self.batch_bar, bg=TEAL_SOFT, fg=TEXT, font=("Microsoft YaHei UI", 9))
        self.batch_label.pack(side=LEFT, padx=8)
        self.batch_buttons = []
        for _ in range(2):
            button = RoundedButton(self.batch_bar, width=88, height=28, radius=5, bg=TEAL_SOFT, fg=TEXT,
                                   activebackground=ACCENT_HOVER)
            button.pack(side=RIGHT, padx=2)
            self.batch_buttons.append(button)
        self.display_page()

    def display_page(self):
        category = self.current_category
        if self.extra_page is not None:
            self.extra_page.destroy()
            self.extra_page = None
        for name, button in self.category_buttons.items():
            active = name == category
            button.fill = TEAL_SOFT if active else SURFACE
            button.fg = TEAL_DARK if active else TEXT
            button.redraw()
        if category == "设置":
            self.detail_panel.pack_forget()
        elif not self.detail_panel.winfo_manager():
            self.detail_panel.pack(before=self.center, side=RIGHT, fill=Y, padx=(1, 0))
        if category in ("历史记录", "设置"):
            self.files_page.pack_forget()
            self.extra_page = Frame(self.center, bg=APP_BG)
            self.extra_page.pack(fill=BOTH, expand=True)
            if category == "设置":
                self.key_revealed = False
                vault_settings.render_settings(self, self.extra_page)
            else:
                self.render_history_page(self.extra_page)
                if self.detail_visible:
                    self.render_history_detail()
            return
        self.files_page.pack(fill=BOTH, expand=True)
        self.category_title.configure(text=category)
        recycling = category == "回收站"
        for b, (text, cmd) in zip(self.batch_buttons, (
                ("恢复", self.restore_selected) if recycling else ("导出", self.export_selected),
                ("永久删除" if recycling else "移到回收站", self.delete_selected))):
            b.command = cmd
            b.set_text(text)
        self.refresh_list(preserve=False)

    def build_file_search(self, master: Frame) -> None:
        search = Frame(master, bg=SURFACE_SOFT, highlightbackground=BORDER, highlightthickness=1)
        search.pack(side=LEFT, fill=X, expand=True)
        Label(search, text="\ue721", fg=MUTED, bg=SURFACE_SOFT, padx=8,
              font=("Segoe MDL2 Assets", 11)).pack(side=LEFT)
        search_text = StringVar(value=self.search_query)
        entry = Entry(search, textvariable=search_text, width=5, bg=SURFACE_SOFT, fg=TEXT,
                      insertbackground=TEXT, relief="flat", font=("Microsoft YaHei UI", 9))
        entry.pack(side=LEFT, fill=X, expand=True, ipady=7)
        placeholder = Label(search, text="搜索文件", fg=MUTED, bg=SURFACE_SOFT,
                            font=("Microsoft YaHei UI", 9), cursor="xterm")
        placeholder.bind("<Button-1>", lambda _event: entry.focus_set())
        timer = None

        def update_placeholder(_event=None):
            if not search_text.get() and entry.focus_get() is not entry:
                placeholder.place(in_=entry, x=0, rely=0.5, anchor="w")
            else:
                placeholder.place_forget()

        def apply_query():
            nonlocal timer
            timer = None
            if entry.winfo_exists() and self.session:
                self.refresh_list()

        def on_search(*_args):
            nonlocal timer
            self.search_query = search_text.get()
            update_placeholder()
            if timer is not None:
                entry.after_cancel(timer)
            timer = entry.after(120, apply_query)

        def cancel_search(_event):
            if timer is not None:
                entry.after_cancel(timer)

        search_text.trace_add("write", on_search)
        entry.bind("<FocusIn>", update_placeholder)
        entry.bind("<FocusOut>", update_placeholder)
        entry.bind("<Escape>", lambda _event: search_text.set(""))
        entry.bind("<Destroy>", cancel_search)
        update_placeholder()

    def show_view_menu(self, button: RoundedButton) -> None:
        menu = Menu(button, tearoff=False, bg=SURFACE, fg=TEXT, activebackground=TEAL_SOFT,
                    activeforeground=TEAL_DARK, font=("Microsoft YaHei UI", 9))
        for mode in ("小图标", "中图标", "大图标"):
            menu.add_command(label=mode, command=lambda value=mode: self.set_view_mode(value))
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            menu.grab_release()

    def animate_drawer(self, panel: Frame, width: int, on_complete=None) -> None:
        pending = getattr(panel, "_drawer_timer", None)
        if pending is not None:
            panel.after_cancel(pending)
        start_width = int(panel.cget("width"))
        started = time.perf_counter()

        def step():
            progress = min(1.0, (time.perf_counter() - started) / 0.19)
            eased = 1 - (1 - progress) ** 3
            panel.configure(width=round(start_width + (width - start_width) * eased))
            panel._drawer_timer = panel.after(15, step) if progress < 1 else None
            if progress == 1 and on_complete:
                on_complete()

        step()

    def stop_drawer_animation(self, event) -> None:
        panel = event.widget
        pending = getattr(panel, "_drawer_timer", None)
        if pending is not None:
            panel.after_cancel(pending)

    def toggle_sidebar(self) -> None:
        self.sidebar_visible = not self.sidebar_visible
        self.sidebar_toggle.icon = "\ue76b" if self.sidebar_visible else "\ue76c"
        self.sidebar_toggle.redraw()
        self.animate_drawer(self.sidebar_panel, 176 if self.sidebar_visible else 54)

    def toggle_details(self) -> None:
        self.detail_visible = not self.detail_visible
        self.detail_toggle.icon = "\ue76c" if self.detail_visible else "\ue76b"
        self.detail_toggle.redraw()
        if self.detail_visible:
            self.detail_content.place(x=34, y=0, width=252, relheight=1)
            if self.current_category == "历史记录":
                self.render_history_detail()
            else:
                self.render_detail()
            self.animate_drawer(self.detail_panel, 286)
        else:
            self.animate_drawer(self.detail_panel, 34, self.detail_content.place_forget)

    def category_counts(self) -> dict[str, int]:
        labels = ("全部文件", "文档", "图片", "视频", "音频", "压缩包", "其他", "回收站")
        return {label: len(filter_records(self.records, label)) for label in labels}

    def build_sidebar(self, master: Frame) -> None:
        self.sidebar_panel = Frame(master, bg=SURFACE, width=176 if self.sidebar_visible else 54)
        self.sidebar_panel.pack(side=LEFT, fill=Y, padx=(0, 1))
        self.sidebar_panel.pack_propagate(False)
        self.sidebar_panel.bind("<Destroy>", self.stop_drawer_animation)
        sidebar = self.sidebar_panel

        self.sidebar_toggle = RoundedButton(
            sidebar, icon="\ue76b" if self.sidebar_visible else "\ue76c", tooltip="展开或收起分类",
            width=32, height=29, radius=7, bg=SURFACE, fg=MUTED, activebackground=NEUTRAL_HOVER,
            command=self.toggle_sidebar,
        )
        self.sidebar_toggle.pack(anchor="e", padx=10, pady=(8, 4))

        counts = self.category_counts()
        self.category_buttons = {}
        icons = (
            ("全部文件", "\ue8b7"), ("文档", "\ue8a5"), ("图片", "\ueb9f"),
            ("视频", "\ue714"), ("音频", "\ue8d6"), ("压缩包", "\uf012"),
            ("其他", "\ue80a"), ("回收站", "\ue74d"), ("历史记录", "\ue81c"),
        )
        for label, icon in icons:
            if label == "回收站":
                Frame(sidebar, bg=BORDER, height=1).pack(fill=X, padx=10, pady=8)
            active = label == self.current_category
            button = RoundedButton(
                sidebar, text=label, trailing=str(counts.get(label, "")), icon=icon, rail=True, tooltip=label,
                width=40, height=34, radius=7, bg=TEAL_SOFT if active else SURFACE,
                fg=TEAL_DARK if active else TEXT, activebackground=ACCENT_HOVER,
                font=("Microsoft YaHei UI", 9, "bold" if active else "normal"),
                command=lambda value=label: self.set_category(value),
            )
            button.pack(fill=X, padx=7, pady=2)
            self.category_buttons[label] = button

        active = self.current_category == "设置"
        button = RoundedButton(sidebar, rail=True, text="设置", icon="\ue713", tooltip="设置",
                               height=34, radius=7, bg=TEAL_SOFT if active else SURFACE,
                               fg=TEAL_DARK if active else TEXT, activebackground=NEUTRAL_HOVER,
                               command=lambda: self.set_category("设置"))
        button.pack(side="bottom", fill=X, padx=7, pady=13)
        self.category_buttons["设置"] = button

    def build_detail_drawer(self, master: Frame) -> None:
        self.detail_panel = panel = Frame(master, bg=SURFACE, width=286 if self.detail_visible else 34)
        panel.pack(side=RIGHT, fill=Y, padx=(1, 0))
        panel.pack_propagate(False)
        panel.bind("<Destroy>", self.stop_drawer_animation)
        self.detail_toggle = RoundedButton(
            panel, icon="\ue76c" if self.detail_visible else "\ue76b", tooltip="展开或收起文件详情",
            width=30, height=29, radius=6, bg=SURFACE, fg=MUTED, activebackground=NEUTRAL_HOVER,
            command=self.toggle_details,
        )
        self.detail_toggle.place(x=2, y=8)
        self.detail_content = content = Frame(panel, bg=SURFACE)
        if self.detail_visible:
            content.place(x=34, y=0, width=252, relheight=1)
        Label(content, text="文件详情", fg=TEXT, bg=SURFACE, font=("Microsoft YaHei UI", 13, "bold")
              ).pack(anchor="w", pady=(12, 10))
        self.detail_canvas = canvas = Canvas(content, bg=SURFACE, highlightthickness=0)
        scrollbar = ttk.Scrollbar(content, style="Vault.Vertical.TScrollbar", command=canvas.yview)
        scrollbar.pack(side=RIGHT, fill=Y)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        canvas.configure(yscrollcommand=scrollbar.set)
        self.detail_body = Frame(canvas, bg=SURFACE)
        window = canvas.create_window(0, 0, window=self.detail_body, anchor="nw")
        self.detail_body.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox(window)))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))

    def set_category(self, category: str) -> None:
        if category == self.current_category or self._transfer_active:
            return
        self.capture_scroll_position()
        self.current_category = category
        self.selected_id = None
        self.checked_ids.clear()
        self.key_revealed = False
        self.display_page()

    def set_view_mode(self, mode: str) -> None:
        if mode == self.view_mode:
            return
        self.capture_scroll_position()
        self.view_mode = mode
        self.refresh_list(preserve=False)

    def visible_records(self) -> list[dict]:
        if self.current_category == "历史记录":
            return []
        records = filter_records(self.records, self.current_category)
        query = getattr(self, "search_query", "").strip().casefold()
        if query:
            return [rec for rec in records if query in rec.get("name", "").casefold()]
        return records

    def render_history_page(self, master: Frame) -> None:
        header = Frame(master, bg=SURFACE)
        header.pack(fill=X, padx=18, pady=(18, 10))
        Label(header, text="历史记录", fg=TEXT, bg=SURFACE, font=("Microsoft YaHei UI", 15, "bold")).pack(side=LEFT)
        Label(header, text=f"共 {len(self.history)} 条加密记录", fg=MUTED, bg=SURFACE, font=("Microsoft YaHei UI", 9)).pack(side=LEFT, padx=12)
        filters = Frame(master, bg=SURFACE)
        filters.pack(fill=X, padx=18, pady=(0, 10))
        actions = ("全部", "软件打开", "解锁", "导入", "打开", "导出", "删除", "恢复", "重命名", "上锁")
        for index, action in enumerate(actions):
            active = action == self.history_filter
            RoundedButton(
                filters,
                text=action,
                width=66,
                height=30,
                radius=12,
                bg=TEAL_SOFT if active else SURFACE_SOFT,
                fg=TEAL_DARK if active else MUTED,
                activebackground=TEAL_SOFT,
                font=("Microsoft YaHei UI", 8, "bold" if active else "normal"),
                command=lambda value=action: self.set_history_filter(value),
            ).grid(row=index // 5, column=index % 5, padx=(0, 4), pady=2)
        host = Frame(master, bg=SURFACE)
        host.pack(fill=BOTH, expand=True, padx=18, pady=(0, 18))
        columns = ("time", "action", "file", "result", "detail")
        tree = ttk.Treeview(host, columns=columns, show="headings", selectmode="none", style="Vault.Treeview")
        labels = {"time": "时间", "action": "操作", "file": "文件", "result": "结果", "detail": "说明"}
        widths = {"time": 150, "action": 80, "file": 190, "result": 70, "detail": 220}
        for column in columns:
            tree.heading(column, text=labels[column])
            tree.column(column, width=widths[column], minwidth=55, anchor="w")
        for index, entry in enumerate(reversed(filter_history(self.history, self.history_filter))):
            tree.insert("", END, iid=f"history-{index}", values=(
                entry.get("time", "-"), entry.get("action", "-"), entry.get("file_name", "-"),
                entry.get("result", "-"), entry.get("detail", "-"),
            ))
        scrollbar = ttk.Scrollbar(host, style="Vault.Vertical.TScrollbar", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=RIGHT, fill=Y)
        tree.pack(side=LEFT, fill=BOTH, expand=True)

    def set_history_filter(self, action: str) -> None:
        self.history_filter = action
        self.display_page()

    def render_history_detail(self) -> None:
        for child in self.detail_body.winfo_children():
            child.destroy()
        Label(self.detail_body, text="安全审计", fg=TEXT, bg=SURFACE, font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w", padx=18, pady=(22, 8))
        Label(
            self.detail_body,
            text="历史记录与文件清单共同加密保存。锁定后无法查看，记录中不会保存主密码或一次性密钥正文。",
            fg=MUTED,
            bg=SURFACE,
            font=("Microsoft YaHei UI", 9),
            wraplength=270,
            justify="left",
        ).pack(anchor="w", padx=18)

    def scroll_position_key(self) -> tuple[str, str]:
        return self.current_category, self.view_mode

    def remember_scroll_position(self, fraction: float) -> None:
        self.scroll_positions[self.scroll_position_key()] = max(0.0, min(1.0, float(fraction)))

    def saved_scroll_position(self) -> float:
        return self.scroll_positions.get(self.scroll_position_key(), 0.0)

    def capture_scroll_position(self) -> None:
        if self.current_category in ("历史记录", "设置"):
            return
        widget = None
        try:
            if getattr(self, "file_tree", None) is not None and self.file_tree.winfo_exists():
                widget = self.file_tree
            elif getattr(self, "icon_canvas", None) is not None and self.icon_canvas.winfo_exists():
                widget = self.icon_canvas
        except Exception:
            return
        if widget:
            view = widget.yview()
            if view:
                self.remember_scroll_position(view[0])

    def restore_scroll_position(self) -> None:
        fraction = self.saved_scroll_position()
        widget = None
        try:
            if self.view_mode == "列表" and getattr(self, "file_tree", None) is not None and self.file_tree.winfo_exists():
                widget = self.file_tree
            elif getattr(self, "icon_canvas", None) is not None and self.icon_canvas.winfo_exists():
                widget = self.icon_canvas
        except Exception:
            return
        if widget:
            widget.yview_moveto(fraction)

    def materialize_thumbnail_source(self, rec: dict) -> Path:
        if rec.get("storage") != "raw-video":
            raise ValueError("只有原始视频可以建立快速缩略图入口。")
        source = record_storage_path(rec)
        folder = TEMP_PATH / "thumbnails" / rec["id"]
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / rec["name"]
        if target.exists():
            try:
                if target.samefile(source):
                    return target
            except OSError:
                pass
            target.unlink(missing_ok=True)
        os.link(source, target)
        return target

    def load_record_preview_image(self, rec: dict, size: int | tuple[int, int], epoch=None) -> Image.Image | None:
        bounds = (size, size) if isinstance(size, int) else size
        category = record_category(rec)
        try:
            if category == "图片":
                if not self.session:
                    return None
                path = record_storage_path(rec, search=False)
                if path.stat().st_size > 32 * 1024 * 1024:
                    return None
                box = json.loads(path.read_text(encoding="utf-8"))
                data = decrypt_bytes(self.session.master_key, box, f"file:{rec['id']}")
                try:
                    with Image.open(io.BytesIO(data)) as source:
                        if source.width * source.height > 48_000_000:
                            return None
                        source.draft("RGB", bounds)
                        source.thumbnail(bounds, Image.Resampling.LANCZOS)
                        image = ImageOps.exif_transpose(source).convert("RGB")
                except Exception:
                    folder = TEMP_PATH / "thumbnails" / rec["id"]
                    source_path = folder / rec["name"]
                    with getattr(self, "_preview_disk_lock", None) or threading.Lock():
                        if epoch is not None and (self._thumbnail_epoch != epoch or not self.session):
                            return None
                        folder.mkdir(parents=True, exist_ok=True)
                        source_path.write_bytes(data)
                    image = windows_shell_thumbnail(source_path, max(*bounds, 96))
                    if image is None:
                        return None
                    image = image.convert("RGB")
            elif category == "视频" and rec.get("storage") == "raw-video":
                image = windows_shell_thumbnail(self.materialize_thumbnail_source(rec), max(*bounds, 96))
                if image is None:
                    return None
                image = image.convert("RGB")
            else:
                return None
            return ImageOps.fit(image, bounds, method=Image.Resampling.LANCZOS)
        except Exception:
            return None

    def preview_image_for_ui(self, rec: dict, size: int | tuple[int, int]) -> Image.Image:
        key = (rec["id"], size)
        image = self._preview_cache.get(key)
        if image is not None:
            return image
        if len(self._preview_cache) >= 768:
            self._preview_cache.pop(next(iter(self._preview_cache)))
        if record_category(rec) == "图片" and self.session:
            image = self.fallback_preview_image(rec, size)
            self._preview_cache[key] = image
            if key not in self._thumbnail_jobs:
                self._thumbnail_jobs.add(key)
                self._thumbnail_pending.put((self._thumbnail_epoch, key, dict(rec), size))
            return image
        if record_category(rec) == "视频" and rec.get("storage") == "raw-video":
            image = self.fallback_preview_image(rec, size)
            self._preview_cache[key] = image
            self.schedule_video_thumbnail(rec, size)
            return image
        image = self.load_record_preview_image(rec, size)
        if image is None:
            image = self.fallback_preview_image(rec, size)
        self._preview_cache[key] = image
        return image

    def schedule_video_thumbnail(self, rec: dict, size: int | tuple[int, int]) -> None:
        key = (rec["id"], size)
        if key in self._thumbnail_jobs or not self.session:
            return
        try:
            source = self.materialize_thumbnail_source(rec)
        except Exception:
            return
        self._thumbnail_jobs.add(key)
        self._thumbnail_pending.put((self._thumbnail_epoch, key, source, size))

    def thumbnail_worker(self) -> None:
        while True:
            epoch, key, source, size = self._thumbnail_pending.get()
            image = None
            try:
                if epoch == self._thumbnail_epoch and isinstance(source, dict):
                    image = self.load_record_preview_image(source, size, epoch)
                elif epoch == self._thumbnail_epoch:
                    bounds = (size, size) if isinstance(size, int) else size
                    image = windows_shell_thumbnail(source, max(*bounds, 96))
                    if image is not None:
                        image = ImageOps.fit(image.convert("RGB"), bounds, method=Image.Resampling.LANCZOS)
            except Exception:
                pass
            finally:
                self._thumbnail_results.put((epoch, key, image))
                self._thumbnail_pending.task_done()

    def poll_thumbnail_results(self) -> None:
        changed = False
        for _ in range(48):
            try:
                epoch, key, image = self._thumbnail_results.get_nowait()
            except queue.Empty:
                break
            if epoch != self._thumbnail_epoch:
                continue
            self._thumbnail_jobs.discard(key)
            if image is not None and self.session:
                if key not in self._preview_cache and len(self._preview_cache) >= 768:
                    self._preview_cache.pop(next(iter(self._preview_cache)))
                self._preview_cache[key] = image
                self._thumbnail_cache.pop(key, None)
                self._thumbnail_changed_ids.add(key[0])
                changed = True
        if changed and hasattr(self, "file_view_host") and not self._thumbnail_refresh_scheduled:
            self._thumbnail_refresh_scheduled = True
            self.root.after(750, self.refresh_thumbnail_view)
        try:
            self.root.after(150, self.poll_thumbnail_results)
        except Exception:
            pass

    def refresh_thumbnail_view(self) -> None:
        self._thumbnail_refresh_scheduled = False
        try:
            if self.session and self.current_category not in ("历史记录", "设置") and self.file_view_host.winfo_exists():
                changed_ids = self._thumbnail_changed_ids
                self._thumbnail_changed_ids = set()
                tree = getattr(self, "file_tree", None)
                if self.view_mode == "列表" and tree is not None and tree.winfo_exists():
                    for rec in self.visible_records():
                        if rec["id"] in changed_ids and tree.exists(rec["id"]):
                            photo = self.list_lead_photo(rec, rec["id"] in self.checked_ids)
                            self._tree_images[rec["id"]] = photo
                            tree.item(rec["id"], image=photo)
                    if self.selected_id in changed_ids:
                        self.render_detail()
                else:
                    for rid in changed_ids:
                        row = self._icon_rows.get(rid)
                        if row:
                            icon, rec, size = row
                            icon.photo = self.record_photo(rec, size)
                            icon.itemconfigure("all", image=icon.photo)
                    if self.selected_id in changed_ids:
                        self.render_detail()
        except Exception:
            pass

    def fallback_preview_image(self, rec: dict, size: int | tuple[int, int]) -> Image.Image:
        if isinstance(size, tuple):
            image = Image.new("RGB", size, SURFACE_SOFT)
            badge = self.fallback_preview_image(rec, min(52, *size))
            image.paste(badge, ((size[0]-badge.width)//2, (size[1]-badge.height)//2))
            return image
        color = FileIcon.COLORS.get(record_category(rec), FileIcon.COLORS["其他"])
        image = Image.new("RGB", (size, size), SURFACE_SOFT)
        draw = ImageDraw.Draw(image)
        margin = max(3, size // 10)
        draw.rounded_rectangle((margin, margin, size - margin, size - margin), radius=max(5, size // 7), fill=color)
        label = str(rec.get("file_type") or file_type_for(Path(rec.get("name", ""))))[:4].upper()
        font = ImageFont.load_default()
        box = draw.textbbox((0, 0), label, font=font)
        draw.text(((size - (box[2] - box[0])) / 2, (size - (box[3] - box[1])) / 2), label, fill="white", font=font)
        return image

    def record_photo(self, rec: dict, size: int):
        key = (rec["id"], size)
        photo = self._thumbnail_cache.get(key)
        if photo is None:
            image = self.preview_image_for_ui(rec, size)
            photo = ImageTk.PhotoImage(image)
            if len(self._thumbnail_cache) >= 512:
                self._thumbnail_cache.pop(next(iter(self._thumbnail_cache)))
            self._thumbnail_cache[key] = photo
        return photo

    def list_lead_photo(self, rec: dict, checked: bool):
        cover = record_category(rec) in ("图片", "视频")
        image = self.preview_image_for_ui(rec, (58, 36) if cover else 34)
        lead = Image.new("RGBA", (94, 46), (0, 0, 0, 0))
        draw = ImageDraw.Draw(lead)
        if rec["id"] == self.selected_id:
            draw.rounded_rectangle((0, 1, 2, 44), radius=1, fill=TEAL_DARK)
        box = (8, 15, 24, 31)
        draw.rounded_rectangle(box, radius=3, fill=TEAL if checked else None, outline=TEAL if checked else MUTED, width=1)
        if checked:
            draw.line((11, 22, 15, 26, 21, 18), fill=SURFACE, width=2, joint="curve")
        mask = Image.new("L", image.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width-1, image.height-1), radius=4, fill=255)
        lead.paste(image, (33+(58-image.width)//2, (46-image.height)//2), mask)
        return ImageTk.PhotoImage(lead)

    def record_icon(self, master, rec: dict, size: int, bg: str):
        return FileIcon(master, rec, size, bg, photo=self.record_photo(rec, size))

    def toggle_checked(self, record_id: str) -> None:
        if record_id in self.checked_ids:
            self.checked_ids.remove(record_id)
        else:
            self.checked_ids.add(record_id)
        self.refresh_list()

    def toggle_check_all_visible(self) -> None:
        visible_ids = {rec["id"] for rec in self.visible_records()}
        if visible_ids and visible_ids.issubset(self.checked_ids):
            self.checked_ids.difference_update(visible_ids)
        else:
            self.checked_ids.update(visible_ids)
        self.refresh_list()

    def action_records(self) -> list[dict]:
        return resolve_action_records(self.visible_records(), self.checked_ids, self.selected_id)

    def refresh_list(self, preserve=True) -> None:
        if (self.current_category in ("设置", "历史记录")
                or not hasattr(self, "file_view_host") or not self.file_view_host.winfo_exists()):
            return
        if preserve:
            self.capture_scroll_position()
        if self._rendered_view != self.view_mode:
            for child in self.file_view_host.winfo_children():
                child.destroy()
            self.file_tree = self.icon_canvas = None
            self._icon_rows = {}
            self._row_signatures = {}
            self._rendered_view = self.view_mode
        for btn, active in ((self.list_toggle, self.view_mode == "列表"), (self.grid_toggle, self.view_mode != "列表")):
            btn.fill = TEAL_SOFT if active else SURFACE_SOFT
            btn.fg = TEAL_DARK if active else MUTED
            btn.redraw()
        if self.view_mode == "列表":
            self.select_all_button.pack_forget()
        else:
            self.select_all_button.pack(side=RIGHT)
        visible = self.visible_records()
        visible_ids = {rec["id"] for rec in visible}
        self.checked_ids.intersection_update(visible_ids)
        counts = self.category_counts()
        for label, button in getattr(self, "category_buttons", {}).items():
            if button.winfo_exists():
                button.trailing = str(counts.get(label, ""))
                button.redraw()
        if self.selected_id not in visible_ids:
            self.selected_id = visible[0]["id"] if visible else None
        checked_count = len(self.checked_ids)
        if checked_count:
            self.batch_label.configure(text=f"已勾选 {checked_count} 项")
            self.batch_bar.pack(before=self.file_view_host, fill=X, padx=14, pady=(0, 4))
        else:
            self.batch_bar.pack_forget()
        suffix = f" · 已勾选 {checked_count} 项" if checked_count else ""
        self.count_label.config(text=f"共 {len(visible)} 个文件{suffix}")
        if self.view_mode == "列表":
            self.render_list_view(visible)
        else:
            self.render_icon_view(visible)
        self.render_detail()
        self.root.after_idle(self.restore_scroll_position)

    def configure_file_table_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Vault.Treeview",
            background=APP_BG,
            fieldbackground=APP_BG,
            foreground=TEXT,
            rowheight=52,
            borderwidth=0,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            font=("Microsoft YaHei UI", 9),
        )
        style.map("Vault.Treeview", background=[("selected", TEAL_SOFT)], foreground=[("selected", TEXT)])
        style.configure(
            "Vault.Treeview.Heading",
            background=SURFACE_SOFT,
            foreground=MUTED,
            relief="flat",
            font=("Microsoft YaHei UI", 8, "bold"),
        )
        style.map("Vault.Treeview.Heading", background=[("active", NEUTRAL_HOVER)],
                  foreground=[("active", TEXT)])
        style.configure("Vault.Vertical.TScrollbar", background=BORDER, troughcolor=APP_BG,
                        bordercolor=APP_BG, arrowcolor=MUTED, lightcolor=BORDER, darkcolor=BORDER,
                        arrowsize=12)
        style.map("Vault.Vertical.TScrollbar", background=[("active", NEUTRAL_HOVER)])

    def render_list_view(self, records: list[dict]) -> None:
        self.icon_canvas = None
        columns = ("name", "type", "imported", "last_open", "count")
        tree = self.file_tree
        if tree is None:
            tree = self.file_tree = ttk.Treeview(self.file_view_host, columns=columns,
                    displaycolumns=("name", "type", "imported"), show="tree headings",
                    style="Vault.Treeview", selectmode="browse")
            tree.column("#0", width=104, minwidth=104, stretch=False, anchor="w")
            for col, title, width in zip(columns, ("文件名称","文件类型","拖入时间","最近打开","打开次数"),
                                         (230,74,150,142,70)):
                tree.heading(col, text=title, anchor="w")
                tree.column(col, width=width, minwidth=60, anchor="w", stretch=col == "name")
            scrollbar = ttk.Scrollbar(self.file_view_host, style="Vault.Vertical.TScrollbar", command=tree.yview)
            pending = [None]
            def paint_visible():
                pending[0] = None
                if not tree.winfo_exists() or self.current_category in ("历史记录", "设置"):
                    return
                records = self._list_records
                low, high = tree.yview()
                start = max(0, int(low*len(records))-1)
                end = min(len(records), int(high*len(records))+2)
                if not tree.winfo_ismapped() or end-start > max(16, tree.winfo_height()//40+10):
                    return
                visible = set()
                for rec in records[start:end]:
                    rid = rec["id"]
                    visible.add(rid)
                    if rid not in self._tree_images and tree.exists(rid):
                        photo = self.list_lead_photo(rec, rid in self.checked_ids)
                        self._tree_images[rid] = photo
                        tree.item(rid, image=photo)
                for rid in self._tree_images.keys() - visible:
                    if tree.exists(rid):
                        tree.item(rid, image="")
                    self._tree_images.pop(rid, None)
            def schedule(*fractions):
                if fractions:
                    scrollbar.set(*fractions)
                if pending[0] is None:
                    pending[0] = tree.after_idle(paint_visible)
            self._queue_list_paint = schedule
            tree.configure(yscrollcommand=schedule)
            tree.bind("<Configure>", lambda _e: schedule())
            tree.bind("<Destroy>", lambda _e: tree.after_cancel(pending[0]) if pending[0] else None)
            tree.pack(side=LEFT, fill=BOTH, expand=True)
            scrollbar.pack(side=RIGHT, fill=Y)
            tree.bind("<<TreeviewSelect>>", self.on_tree_select)
            tree.bind("<Button-1>", self.on_tree_click, add="+")
            tree.bind("<Double-Button-1>", lambda _event: self.open_selected())
            tree.bind("<Button-3>", self.on_tree_right_click)
            self._tree_images = {}
            self._row_signatures = {}

        visible = {r["id"] for r in records}
        self._list_records = records
        old = tree.get_children()
        removed = set(old) - visible
        if removed:
            tree.delete(*removed)
        for rid in removed:
            self._row_signatures.pop(rid, None)
            self._tree_images.pop(rid, None)
        tree.heading("#0", text="☑ 全选" if visible and visible <= self.checked_ids else "☐ 全选",
                     command=self.toggle_check_all_visible, anchor="w")
        for index, rec in enumerate(records):
            rid = rec["id"]
            values = (rec["name"], rec.get("file_type","-"), rec.get("imported_at","-"),
                      rec.get("last_opened_at") or "-", rec.get("open_count", 0))
            state = (values, rid in self.checked_ids, rid == self.selected_id)
            prior = self._row_signatures.get(rid)
            if prior == state:
                continue
            if prior is None:
                tree.insert("", index, iid=rid, values=values)
            else:
                self._tree_images.pop(rid, None)
                tree.item(rid, values=values)
            self._row_signatures[rid] = state
        self._queue_list_paint()
        if self.selected_id and tree.exists(self.selected_id) and tree.selection() != (self.selected_id,):
            tree.selection_set(self.selected_id)
            tree.focus(self.selected_id)

    def bind_record_widget(self, widget, record_id: str) -> None:
        widget.bind("<Button-1>", lambda _event, rid=record_id: self.select_record_by_id(rid))
        widget.bind("<Double-Button-1>", lambda _event, rid=record_id: self.open_record_by_id(rid))
        widget.bind("<Button-3>", lambda event, rid=record_id: self.on_icon_right_click(event, rid))

    def render_icon_view(self, records: list[dict]) -> None:
        self.file_tree = None
        self._grid_records = records
        specs = {"小图标": (40, 88, 3), "中图标": (58, 128, 3), "大图标": (82, 166, 2)}
        size, height, cols = specs[self.view_mode]
        canvas = self.icon_canvas
        if canvas is None:
            canvas = self.icon_canvas = Canvas(self.file_view_host, bg=APP_BG, highlightthickness=0)
            bar = ttk.Scrollbar(self.file_view_host, style="Vault.Vertical.TScrollbar", command=canvas.yview)
            bar.pack(side=RIGHT, fill=Y)
            canvas.pack(fill=BOTH, expand=True)
            self._grid_items = {}
            pending = [None]

            def defer(*fractions):
                if fractions:
                    bar.set(*fractions)
                if pending[0] is None:
                    pending[0] = canvas.after_idle(paint)

            def paint():
                pending[0] = None
                if self.icon_canvas is canvas and canvas.winfo_exists():
                    self.paint_grid(canvas, size, height, cols)
            def wheel(event):
                canvas.yview_scroll(-int(event.delta / 120) or (-1 if event.delta > 0 else 1), "units")
                return "break"
            canvas.configure(yscrollcommand=defer, yscrollincrement=32)
            canvas.bind("<MouseWheel>", wheel)
            canvas.bind("<Configure>", lambda _event: defer())
            canvas.bind("<Destroy>", lambda _e: canvas.after_cancel(pending[0]) if pending[0] else None)
        canvas.configure(scrollregion=(0, 0, 1, ((len(records)+cols-1)//cols)*height))
        self.paint_grid(canvas, size, height, cols)

    def paint_grid(self, canvas, size, height, cols):
        records = self._grid_records
        first = max(0, int(canvas.canvasy(0)//height)-1)*cols
        end = min(len(records), (max(0, int(canvas.canvasy(canvas.winfo_height())//height))+2)*cols)
        width = max(40, canvas.winfo_width() // cols)
        visible = set()
        for i in range(first, end):
            rec = records[i]
            rid = rec["id"]
            selected, checked = rid == self.selected_id, rid in self.checked_ids
            signature = (i, width, selected, checked, rec["name"], rec.get("size"))
            visible.add(rid)
            old = self._grid_items.get(rid)
            if old and old[0] == signature:
                continue
            if old:
                canvas.delete(old[1])
                old[2].destroy()
            bg = TEAL_SOFT if selected else SURFACE_SOFT
            tile = Frame(canvas, bg=bg, highlightthickness=1, highlightbackground=TEAL if selected else BORDER)
            window = canvas.create_window(i%cols*width+4, i//cols*height+3, anchor="nw",
                                          width=max(10,width-8), height=height-6, window=tile)
            self._grid_items[rid] = (signature, window, tile)
            icon = self.record_icon(tile, rec, size, bg)
            self._icon_rows[rid] = (icon, rec, size)
            icon.pack(pady=(3,0))
            label = Label(tile, text=rec["name"], bg=bg, fg=TEXT, font=("Microsoft YaHei UI", 9), wraplength=max(60,width-22))
            label.pack()
            cb = CheckBox(tile, checked, lambda value=rid: self.toggle_checked(value), bg=bg)
            cb.place(x=4,y=4)
            for widget in (tile, icon, label):
                self.bind_record_widget(widget, rid)
            for widget in (tile, icon, label, cb):
                widget.bind("<MouseWheel>", lambda e: canvas.event_generate("<MouseWheel>", delta=e.delta))
        for rid in self._grid_items.keys() - visible:
            _, window, tile = self._grid_items.pop(rid)
            canvas.delete(window)
            tile.destroy()
            self._icon_rows.pop(rid, None)

    def on_tree_click(self, event) -> str | None:
        if self.file_tree.identify_region(event.x, event.y) == "tree":
            record_id = self.file_tree.identify_row(event.y)
            bounds = self.file_tree.bbox(record_id, "#0") if record_id else ()
            if bounds:
                left, top, width, height = bounds
                mid = top + height // 2
                # ttk inserts its own indicator space before the row image; it varies with DPI.
                image_x = next((x for x in range(left, left + width)
                                if self.file_tree.identify_element(x, mid).endswith("image")), None)
                if (image_x is not None and 4 <= event.x - image_x <= 28
                        and abs(event.y - mid) <= 12):
                    self.toggle_checked(record_id)
                    return "break"
        return None

    def on_tree_right_click(self, event) -> str:
        record_id = self.file_tree.identify_row(event.y)
        if record_id:
            self.prepare_context_selection(record_id)
            self.file_tree.selection_set(record_id)
            self.file_tree.focus(record_id)
            self.render_detail()
            self.show_record_context_menu(event, record_id)
            self.refresh_list()
        return "break"

    def on_icon_right_click(self, event, record_id: str) -> str:
        self.prepare_context_selection(record_id)
        self.render_detail()
        self.show_record_context_menu(event, record_id)
        self.refresh_list()
        return "break"

    def prepare_context_selection(self, record_id: str) -> None:
        if record_id not in self.checked_ids:
            self.checked_ids = {record_id}
        self.selected_id = record_id

    def select_record_by_id(self, record_id: str) -> None:
        self.selected_id = record_id
        self.refresh_list()

    def open_record_by_id(self, record_id: str) -> None:
        self.selected_id = record_id
        self.open_selected()

    def on_tree_select(self, _event=None) -> None:
        if not hasattr(self, "file_tree"):
            return
        selection = self.file_tree.selection()
        if selection:
            previous = self.selected_id
            self.selected_id = selection[0]
            if previous != self.selected_id:
                for rec in self.records:
                    rid = rec["id"]
                    if rid in (previous, self.selected_id) and self.file_tree.exists(rid):
                        photo = self.list_lead_photo(rec, rid in self.checked_ids)
                        self._tree_images[rid] = photo
                        self.file_tree.item(rid, image=photo)
            self.render_detail()

    def selected_record(self) -> dict | None:
        if not self.selected_id:
            return None
        return next((rec for rec in self.records if rec.get("id") == self.selected_id), None)

    def on_select(self, _event=None) -> None:
        self.render_detail()

    def render_detail(self) -> None:
        if self.current_category in ("设置", "历史记录"):
            return
        if not getattr(self, "detail_visible", True) or not hasattr(self, "detail_body"):
            return
        if self.current_category == "历史记录":
            return
        for child in self.detail_body.winfo_children():
            child.destroy()
        rec = self.selected_record()
        checked_records = [item for item in self.visible_records() if item.get("id") in self.checked_ids]
        if len(checked_records) > 1:
            self.render_bulk_detail(checked_records)
            return
        if not rec:
            Label(self.detail_body, text="未选中文件", fg=MUTED, bg=SURFACE,
                  font=("Microsoft YaHei UI", 9)).pack(anchor="w", pady=8)
            return

        preview = Frame(self.detail_body, bg=SURFACE_SOFT, height=126)
        preview.pack(fill=X, padx=(0, 8), pady=(0, 10))
        preview.pack_propagate(False)
        if record_category(rec) == "图片" or rec.get("storage") == "raw-video":
            image = self.preview_image_for_ui(rec, (222, 126))
            photo = ImageTk.PhotoImage(image)
            image_label = Label(preview, image=photo, bg=SURFACE_SOFT)
            image_label.image = photo
            image_label.pack(expand=True)
        else:
            self.record_icon(preview, rec, 62, SURFACE_SOFT).pack(expand=True)
        Label(self.detail_body, text=rec["name"], fg=TEXT, bg=SURFACE,
              font=("Microsoft YaHei UI", 11, "bold"), wraplength=216, justify="left"
              ).pack(anchor="w", pady=(0, 8))

        try:
            stored_path = record_storage_path(rec, search=False)
            relative_path = stored_path.relative_to(DATA_ROOT).as_posix() if stored_path.exists() else rec.get("stored_relpath", "未找到")
        except Exception:
            relative_path = rec.get("stored_relpath", "未找到")

        fields = (
            ("文件类型", rec.get("file_type", "-")),
            ("文件大小", format_size(rec.get("size"))),
            ("拖入时间", rec.get("imported_at", "-")),
            ("最近打开", rec.get("last_opened_at") or "-"),
            ("打开次数", str(rec.get("open_count", 0))),
            ("打开方式", rec.get("last_open_method") or "-"),
            ("是否导出", "是" if rec.get("exported") else "否"),
            ("存储位置", relative_path),
        )
        info = Frame(self.detail_body, bg=SURFACE)
        info.pack(fill=X, padx=(0, 8))
        for label, value in fields:
            if label == "存储位置":
                continue
            row = Frame(info, bg=SURFACE)
            row.pack(fill=X, pady=3)
            Label(row, text=label, width=8, anchor="w", fg=MUTED, bg=SURFACE, font=("Microsoft YaHei UI", 8)).pack(side=LEFT)
            Label(row, text=value, anchor="w", fg=TEXT, bg=SURFACE, font=("Microsoft YaHei UI", 8), wraplength=155, justify="left").pack(side=LEFT, fill=X, expand=True)

        actions = Frame(self.detail_body, bg=SURFACE)
        actions.pack(fill=X, padx=(0, 8), pady=(10, 14))
        if checked_records:
            Label(actions, text=f"以下操作将作用于已勾选的 {len(checked_records)} 项", fg=TEAL_DARK, bg=SURFACE, font=("Microsoft YaHei UI", 8, "bold")).pack(anchor="w", pady=(0, 5))
        if rec.get("deleted"):
            RoundedButton(actions, text="恢复文件", height=38, bg=TEAL, activebackground=PRIMARY_HOVER, command=self.restore_selected).pack(fill=X, pady=3)
            RoundedButton(actions, text="永久删除", height=38, bg=DANGER_SOFT, fg=DANGER, activebackground=DANGER_HOVER, command=self.delete_selected).pack(fill=X, pady=3)
            return
        if rec.get("kind") != "folder":
            RoundedButton(actions, text="用默认程序打开", height=38, radius=8, bg=TEAL_SOFT, fg=TEAL_DARK, outline=TEAL_DARK,
                          activebackground=ACCENT_HOVER, command=self.open_selected).pack(fill=X, pady=(0, 5))
        shortcuts = Frame(actions, bg=SURFACE)
        shortcuts.pack(fill=X)
        for label, command in (("打开文件夹", self.open_selected_folder), ("导出", self.export_selected)):
            RoundedButton(shortcuts, text=label, width=96, height=34, radius=8,
                          bg=SURFACE_SOFT, fg=TEXT, activebackground=NEUTRAL_HOVER,
                          command=command).pack(side=LEFT, fill=X, expand=True, padx=2)
        more = RoundedButton(actions, text="更多操作", height=30, radius=8, bg=SURFACE,
                             fg=MUTED, activebackground=NEUTRAL_HOVER,
                             command=lambda: self.show_detail_actions(more))
        more.pack(fill=X, pady=(4, 0))
        Label(actions, text=f"存储位置：{relative_path}", fg=MUTED, bg=SURFACE, wraplength=208,
              justify="left", font=("Microsoft YaHei UI", 8)).pack(anchor="w", pady=(12, 0))

    def show_detail_actions(self, button: RoundedButton) -> None:
        menu = Menu(button, tearoff=False)
        menu.add_command(label="重命名", command=self.rename_selected)
        menu.add_command(label="移动到其他隐藏位置", command=self.move_selected_internal)
        menu.add_command(label="移到回收站", command=self.delete_selected)
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            menu.grab_release()

    def render_bulk_detail(self, records: list[dict]) -> None:
        Label(self.detail_body, text=f"已勾选 {len(records)} 项", fg=TEXT, bg=SURFACE, font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w", padx=18, pady=(24, 6))
        total_size = sum(int(rec.get("size") or 0) for rec in records)
        Label(self.detail_body, text=f"总大小 {format_size(total_size)}", fg=MUTED, bg=SURFACE, font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=18)
        categories: dict[str, int] = {}
        for rec in records:
            category = record_category(rec)
            categories[category] = categories.get(category, 0) + 1
        summary = " · ".join(f"{name} {count}" for name, count in categories.items())
        Label(self.detail_body, text=summary, fg=TEXT, bg=SURFACE_SOFT, font=("Microsoft YaHei UI", 9), wraplength=270, justify="left", padx=12, pady=12).pack(fill=X, padx=18, pady=(16, 0))

        actions = Frame(self.detail_body, bg=SURFACE)
        actions.pack(side="bottom", fill=X, padx=18, pady=18)
        if self.current_category == "回收站":
            RoundedButton(actions, text=f"恢复 {len(records)} 项", height=40, bg=TEAL, activebackground=PRIMARY_HOVER, command=self.restore_selected).pack(fill=X, pady=4)
            RoundedButton(actions, text=f"永久删除 {len(records)} 项", height=40, bg=DANGER_SOFT, fg=DANGER, activebackground=DANGER_HOVER, command=self.delete_selected).pack(fill=X, pady=4)
        else:
            RoundedButton(actions, text=f"导出 {len(records)} 项", height=40, bg=TEAL, activebackground=PRIMARY_HOVER, command=self.export_selected).pack(fill=X, pady=4)
            RoundedButton(actions, text=f"移到回收站 {len(records)} 项", height=40, bg=DANGER_SOFT, fg=DANGER, activebackground=DANGER_HOVER, command=self.delete_selected).pack(fill=X, pady=4)

    def update_key_display(self) -> None:
        if not hasattr(self, "key_value_label"):
            return
        key = self.current_one_time_key()
        if not key:
            text = "旧版密钥不可显示" if self.session and self.session.unlock_method == "主密码" else "本次解锁不可查看"
            self.key_value_label.config(text=text, fg=MUTED)
            self.key_toggle_button.icon = "\ue7b3"
            self.key_toggle_button.redraw()
            return
        display = key if self.key_revealed else "••••••••"
        self.key_value_label.config(text=display, fg=TEXT)
        self.key_toggle_button.icon = "\ued1a" if self.key_revealed else "\ue7b3"
        self.key_toggle_button.redraw()

    def toggle_key_visibility(self) -> None:
        if not self.current_one_time_key():
            return
        self.key_revealed = not self.key_revealed
        self.update_key_display()

    def copy_current_key(self) -> None:
        key = self.current_one_time_key()
        if not key:
            if hasattr(self, "key_hint_label"):
                self.key_hint_label.config(text="请先生成新密钥")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(key)
        self.root.update()
        if hasattr(self, "key_hint_label"):
            self.key_hint_label.config(text="已复制")

    def open_selected_folder(self) -> None:
        rec = self.selected_record()
        if not rec:
            return
        try:
            self.open_record_folder(rec)
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"打开文件夹失败：{exc}")

    def move_selected_internal(self) -> None:
        rec = self.selected_record()
        if not rec:
            return
        try:
            target = self.move_record_internal(rec)
            self.save_records()
            self.refresh_list()
            messagebox.showinfo(APP_NAME, f"已移动到新的隐藏位置：\n{target.relative_to(DATA_ROOT)}")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"移动失败：{exc}")

    def restore_selected(self) -> None:
        records = self.action_records()
        if not records:
            return
        self.restore_records(records)
        for rec in records:
            self.add_history("恢复", rec.get("name"), save=False)
        self.save_records()
        self.checked_ids.difference_update(rec["id"] for rec in records)
        self.selected_id = None
        self.refresh_list()

    def move_records_to_recycle_bin(self, records: list[dict]) -> None:
        deleted_at = now_text()
        for rec in records:
            rec["deleted"] = True
            rec["deleted_at"] = deleted_at

    def restore_records(self, records: list[dict]) -> None:
        for rec in records:
            rec["deleted"] = False
            rec.pop("deleted_at", None)

    def rename_record(self, rec: dict, new_stem: str) -> str:
        stem = str(new_stem).strip()
        if not stem:
            raise ValueError("文件名不能为空。")
        if any(char in stem for char in '<>:"/\\|?*') or stem.endswith((".", " ")):
            raise ValueError("文件名包含 Windows 不允许使用的字符。")
        suffix = "" if rec.get("kind") == "folder" else Path(rec.get("name", "")).suffix
        new_name = f"{stem}{suffix}"
        duplicate = next(
            (
                item for item in self.records
                if item.get("id") != rec.get("id") and item.get("name", "").casefold() == new_name.casefold()
            ),
            None,
        )
        if duplicate:
            raise ValueError("保险柜中已经存在同名资料。")
        old_name = rec.get("name", "")
        rec["name"] = new_name
        self.add_history("重命名", new_name, detail=f"{old_name} -> {new_name}", save=False)
        if self.session:
            try:
                self.save_records()
            except Exception:
                rec["name"] = old_name
                if self.history and self.history[-1].get("action") == "重命名":
                    self.history.pop()
                raise
        return new_name

    def rename_selected(self) -> None:
        rec = self.selected_record()
        if not rec or len(self.action_records()) > 1:
            return
        current_stem = rec.get("name", "") if rec.get("kind") == "folder" else Path(rec.get("name", "")).stem
        value = simpledialog.askstring(APP_NAME, "输入新的文件名称：", initialvalue=current_stem, parent=self.root)
        if value is None:
            return
        try:
            self.rename_record(rec, value)
            self.refresh_list()
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"重命名失败：{exc}")

    def permanently_delete_records(self, records: list[dict]) -> int:
        for rec in records:
            self.remove_record_temp_entries(rec, strict=True)
        deleted_ids = {rec["id"] for rec in records}
        staging_root = VAULT_DIR / "delete_staging"
        staging_root.mkdir(parents=True, exist_ok=True)
        moved: list[tuple[Path, Path]] = []
        original_records = self.records
        try:
            for rec in records:
                source = record_storage_path(rec)
                target_dir = staging_root / rec["id"]
                target_dir.mkdir(parents=True, exist_ok=True)
                target = target_dir / source.name
                if target.exists():
                    target.unlink()
                source.replace(target)
                moved.append((source, target))
            self.records = [rec for rec in self.records if rec.get("id") not in deleted_ids]
            if getattr(self, "session", None):
                self.save_records()
        except Exception:
            self.records = original_records
            for source, target in reversed(moved):
                if target.exists():
                    source.parent.mkdir(parents=True, exist_ok=True)
                    target.replace(source)
            raise
        pending = 0
        for _source, target in moved:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pending += 1
                continue
            try:
                target.parent.rmdir()
            except OSError:
                pass
        try:
            staging_root.rmdir()
        except OSError:
            pass
        return pending

    def remove_record_temp_entries(self, rec: dict, strict: bool = False) -> list[Path]:
        targets = (TEMP_PATH / rec["id"], TEMP_PATH / "thumbnails" / rec["id"])
        failures: list[Path] = []
        for target in targets:
            if not target.exists():
                continue
            try:
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            except OSError:
                failures.append(target)
        if strict and failures:
            raise RuntimeError("无法清理该资料的临时文件，请先关闭正在使用它的系统程序。")
        return failures

    def encrypt_file_into_vault(self, source: Path, display_name: str, file_type: str, kind: str) -> None:
        if not self.session:
            return
        data = source.read_bytes()
        record_id = secrets.token_hex(16)
        payload = {
            "id": record_id,
            "name": display_name,
            "kind": kind,
            "file_type": file_type,
            "imported_at": now_text(),
            "last_opened_at": None,
            "open_count": 0,
            "last_open_method": None,
            "exported": False,
            "deleted": False,
            "size": len(data),
            "stored_name": f"{record_id}.xhv",
        }
        box = encrypt_bytes(self.session.master_key, data, f"file:{record_id}")
        stored_path = choose_storage_bucket() / payload["stored_name"]
        try:
            atomic_write_text(stored_path, json.dumps(box, ensure_ascii=False))
            set_record_storage_path(payload, stored_path)
            self.records.append(payload)
            self.add_history("导入", payload["name"], save=False)
            try:
                self.save_records()
            except Exception:
                self.records.remove(payload)
                if self.history and self.history[-1].get("action") == "导入":
                    self.history.pop()
                raise
        except Exception:
            stored_path.unlink(missing_ok=True)
            raise

    def store_raw_video_into_vault(self, source: Path) -> None:
        if not self.session:
            return
        record_id = secrets.token_hex(16)
        stored_name = f"{record_id}.xhraw"
        payload = {
            "id": record_id,
            "name": source.name,
            "kind": "file",
            "storage": "raw-video",
            "file_type": file_type_for(source),
            "imported_at": now_text(),
            "last_opened_at": None,
            "open_count": 0,
            "last_open_method": None,
            "exported": False,
            "deleted": False,
            "size": source.stat().st_size,
            "stored_name": stored_name,
        }
        stored_path = choose_storage_bucket() / stored_name
        shutil.copy2(source, stored_path)
        try:
            set_record_storage_path(payload, stored_path)
            self.records.append(payload)
            self.add_history("导入", payload["name"], save=False)
            try:
                self.save_records()
            except Exception:
                self.records.remove(payload)
                if self.history and self.history[-1].get("action") == "导入":
                    self.history.pop()
                raise
            try:
                source.unlink()
            except Exception:
                self.records.remove(payload)
                if self.history and self.history[-1].get("action") == "导入":
                    self.history.pop()
                self.save_records()
                raise
        except Exception:
            stored_path.unlink(missing_ok=True)
            raise

    def import_files(self) -> None:
        paths = filedialog.askopenfilenames(title=f"选择要放入{APP_NAME}的文件")
        if paths:
            vault_transfers.start_import(self, [Path(raw) for raw in paths])

    def import_folder(self) -> None:
        raw = filedialog.askdirectory(title=f"选择要放入{APP_NAME}的文件夹")
        if raw:
            vault_transfers.start_import(self, [Path(raw)])

    def import_paths(self, paths, notify: bool = True) -> int:
        if not self.session:
            if notify:
                messagebox.showwarning(APP_NAME, "请先解锁保险柜。")
            return 0
        imported = 0
        failures: list[str] = []
        for raw in paths:
            source = Path(raw)
            if not source.exists():
                failures.append(f"{source.name}：文件不存在")
                continue
            try:
                if source.is_dir():
                    self.import_folder_path(source)
                elif source.is_file():
                    if is_video_name(source):
                        self.store_raw_video_into_vault(source)
                    else:
                        self.encrypt_file_into_vault(source, source.name, file_type_for(source), "file")
                        source.unlink()
                else:
                    continue
                imported += 1
            except Exception as exc:
                failures.append(f"{source.name}：{exc}")
        if hasattr(self, "file_view_host"):
            self.refresh_list()
        if notify:
            if imported:
                messagebox.showinfo(APP_NAME, f"已移动进保险柜：{imported}项资料。")
            if failures:
                messagebox.showwarning(APP_NAME, "以下资料未能导入：\n" + "\n".join(failures[:8]))
        return imported

    def import_folder_path(self, folder: Path) -> None:
        temp_zip = Path(tempfile.gettempdir()) / f"h_vault_{secrets.token_hex(8)}.zip"
        try:
            with zipfile.ZipFile(temp_zip, "w", zipfile.ZIP_DEFLATED) as archive:
                for item in folder.rglob("*"):
                    if item.is_file():
                        archive.write(item, item.relative_to(folder.parent))
            self.encrypt_file_into_vault(temp_zip, folder.name, "文件夹", "folder")
        finally:
            temp_zip.unlink(missing_ok=True)
        shutil.rmtree(folder)

    def decrypt_record_to(self, rec: dict, target: Path) -> None:
        if not self.session:
            raise RuntimeError("locked")
        if rec.get("storage") == "raw-video":
            shutil.copy2(record_storage_path(rec), target)
            return
        box = json.loads(record_storage_path(rec).read_text(encoding="utf-8"))
        data = decrypt_bytes(self.session.master_key, box, f"file:{rec['id']}")
        target.write_bytes(data)

    def materialize_record_for_open(self, rec: dict, target: Path) -> None:
        if rec.get("storage") != "raw-video":
            self.decrypt_record_to(rec, target)
            return
        source = record_storage_path(rec)
        if target.exists():
            target.unlink()
        try:
            os.link(source, target)
        except OSError:
            raise RuntimeError("当前磁盘不支持快速视频入口。请把软件和数据目录放在 NTFS 磁盘后再试。")

    def prepare_record_for_open(self, rec: dict) -> Path:
        if rec.get("kind") == "folder":
            raise RuntimeError("文件夹请使用“导出”恢复到指定位置。")
        suffix = Path(rec.get("name", "")).suffix.lower()
        if is_video_name(rec.get("name", "")) and rec.get("storage") != "raw-video":
            raise RuntimeError("这是旧版加密视频，无法直接秒开。请先导出后重新导入一次。")
        safe_dir = TEMP_PATH / rec["id"]
        safe_dir.mkdir(parents=True, exist_ok=True)
        if rec.get("storage") == "raw-video":
            target = safe_dir / f"{Path(rec['name']).stem}-{int(time.time() * 1000)}{suffix}"
            self.materialize_record_for_open(rec, target)
            return target
        target = safe_dir / rec["name"]
        self.decrypt_record_to(rec, target)
        return target

    def move_record_internal(self, rec: dict) -> Path:
        source = record_storage_path(rec)
        if not source.exists():
            raise FileNotFoundError(f"找不到保险柜资料：{rec.get('name') or rec.get('stored_name')}")
        for _ in range(20):
            target = choose_storage_bucket(exclude=source.parent) / source.name
            if not target.exists():
                source.replace(target)
                set_record_storage_path(rec, target)
                return target
        raise RuntimeError("暂时找不到空闲的隐藏存储位置。")

    def open_record_folder(self, rec: dict) -> None:
        path = record_storage_path(rec)
        if not path.exists():
            raise FileNotFoundError(f"找不到保险柜资料：{rec.get('name') or rec.get('stored_name')}")
        subprocess.Popen(["explorer.exe", "/select,", str(path)])

    def run_background(self, work, on_success, busy_text: str) -> None:
        self.root.config(cursor="watch")
        self.root.title(f"{APP_NAME} - {busy_text}")

        def worker() -> None:
            try:
                result = work()
            except Exception as exc:
                self.root.after(0, lambda: self.background_failed(exc))
                return
            self.root.after(0, lambda: self.background_succeeded(result, on_success))

        threading.Thread(target=worker, daemon=True).start()

    def background_failed(self, exc: Exception) -> None:
        self.root.config(cursor="")
        self.root.title(APP_NAME)
        messagebox.showerror(APP_NAME, f"操作失败：{exc}")

    def background_succeeded(self, result, on_success) -> None:
        self.root.config(cursor="")
        self.root.title(APP_NAME)
        on_success(result)

    def finish_open_record(self, rec: dict, target: Path) -> None:
        os.startfile(str(target))
        self.mark_record_opened(rec)

    def mark_record_opened(self, rec: dict) -> None:
        rec["last_opened_at"] = now_text()
        rec["open_count"] = int(rec.get("open_count", 0)) + 1
        rec["last_open_method"] = self.session.unlock_method if self.session else "-"
        self.add_history("打开", rec.get("name"), detail=rec["last_open_method"], save=False)
        self.save_records()
        if getattr(self, "file_tree", None) is not None:
            try:
                if self.file_tree.winfo_exists() and self.file_tree.exists(rec["id"]):
                    self.file_tree.item(
                        rec["id"],
                        values=(
                            rec["name"],
                            rec.get("file_type", "-"),
                            rec.get("imported_at", "-"),
                            rec.get("last_opened_at") or "-",
                            rec.get("open_count", 0),
                        ),
                    )
            except Exception:
                pass
        self.render_detail()

    def open_raw_video_record(self, rec: dict) -> None:
        target = self.prepare_record_for_open(rec)
        self.finish_open_record(rec, target)

    def open_selected(self) -> None:
        rec = self.selected_record()
        if not rec:
            return
        if rec.get("kind") == "folder":
            messagebox.showinfo(APP_NAME, "文件夹请使用“导出”恢复到指定位置。")
            return
        self.start_open_record(rec, False)

    def open_with_record(self, rec: dict) -> None:
        self.start_open_record(rec, True)

    def start_open_record(self, rec: dict, choose_app: bool) -> None:
        if self._open_in_progress:
            messagebox.showinfo(APP_NAME, "正在打开文件，请稍候。")
            return
        self._open_in_progress = True
        self.root.title(f"{APP_NAME} - 正在打开文件")

        def worker() -> None:
            try:
                target = self.prepare_record_for_open(rec)
                if choose_app:
                    subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", str(target)])
                else:
                    os.startfile(str(target))
                self._open_results.put((rec, None))
            except Exception as exc:
                self._open_results.put((rec, str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def poll_open_results(self) -> None:
        try:
            while True:
                try:
                    rec, error = self._open_results.get_nowait()
                except queue.Empty:
                    break
                self._open_in_progress = False
                self.root.title(APP_NAME)
                if error:
                    messagebox.showerror(APP_NAME, f"打开失败：{error}")
                elif self.session:
                    self.mark_record_opened(rec)
        finally:
            self.root.after(100, self.poll_open_results)

    def open_with_record_by_id(self, record_id: str) -> None:
        rec = next((item for item in self.records if item.get("id") == record_id), None)
        if rec:
            self.selected_id = record_id
            self.open_with_record(rec)

    def show_record_context_menu(self, event, record_id: str) -> None:
        rec = next((item for item in self.records if item.get("id") == record_id), None)
        if not rec:
            return
        menu = Menu(self.root, tearoff=False, font=("Microsoft YaHei UI", 9))
        if rec.get("kind") != "folder":
            menu.add_command(label="打开", command=lambda: self.open_record_by_id(record_id))
            menu.add_command(label="打开方式...", command=lambda: self.open_with_record_by_id(record_id))
            menu.add_separator()
        targets = self.action_records()
        count = len(targets)
        if count == 1:
            menu.add_command(label="重命名", command=self.rename_selected)
        menu.add_command(label=f"导出{f'（{count}项）' if count > 1 else ''}", command=self.export_selected)
        menu.add_command(label="打开所在位置", command=self.open_selected_folder)
        menu.add_separator()
        if rec.get("deleted"):
            menu.add_command(label=f"恢复{f'（{count}项）' if count > 1 else ''}", command=self.restore_selected)
            menu.add_command(label=f"永久删除{f'（{count}项）' if count > 1 else ''}", command=self.delete_selected)
        else:
            menu.add_command(label=f"移到回收站{f'（{count}项）' if count > 1 else ''}", command=self.delete_selected)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def available_export_path(self, destination: Path, name: str) -> Path:
        target = destination / name
        if not target.exists():
            return target
        stem = Path(name).stem
        suffix = Path(name).suffix
        index = 1
        while True:
            candidate = destination / f"{stem} ({index}){suffix}"
            if not candidate.exists():
                return candidate
            index += 1

    def export_records_to(self, records: list[dict], dest_dir: Path) -> int:
        dest_dir.mkdir(parents=True, exist_ok=True)
        if not hasattr(self, "records"):
            self.records = list(records)
        exported = 0
        for rec in records:
            target = self.available_export_path(dest_dir, rec["name"])
            if rec.get("kind") == "folder":
                temp_zip = TEMP_PATH / f"{rec['id']}.zip"
                temp_extract = TEMP_PATH / f"export-{rec['id']}"
                if temp_extract.exists():
                    shutil.rmtree(temp_extract)
                temp_extract.mkdir(parents=True)
                try:
                    self.decrypt_record_to(rec, temp_zip)
                    with zipfile.ZipFile(temp_zip, "r") as zf:
                        extract_root = temp_extract.resolve()
                        for member in zf.infolist():
                            member_path = (temp_extract / member.filename).resolve()
                            try:
                                member_path.relative_to(extract_root)
                            except ValueError as exc:
                                raise ValueError("文件夹压缩包包含无效路径。") from exc
                        zf.extractall(temp_extract)
                    children = list(temp_extract.iterdir())
                    if len(children) == 1 and children[0].is_dir():
                        shutil.move(str(children[0]), str(target))
                    else:
                        target.mkdir()
                        for child in children:
                            shutil.move(str(child), str(target / child.name))
                finally:
                    temp_zip.unlink(missing_ok=True)
                    if temp_extract.exists():
                        shutil.rmtree(temp_extract, ignore_errors=True)
            else:
                self.decrypt_record_to(rec, target)
            source = record_storage_path(rec)
            staging_root = VAULT_DIR / "delete_staging" / rec["id"]
            staging_root.mkdir(parents=True, exist_ok=True)
            staged = staging_root / source.name
            source.replace(staged)
            old_records = self.records
            self.records = [item for item in self.records if item.get("id") != rec.get("id")]
            self.add_history("导出", rec.get("name"), save=False)
            try:
                if self.session:
                    self.save_records()
            except Exception:
                self.records = old_records
                if self.history and self.history[-1].get("action") == "导出":
                    self.history.pop()
                source.parent.mkdir(parents=True, exist_ok=True)
                staged.replace(source)
                raise
            try:
                staged.unlink(missing_ok=True)
                staging_root.rmdir()
            except OSError:
                pass
            exported += 1
        return exported

    def export_selected(self) -> None:
        records = self.action_records()
        if not records:
            return
        folder = filedialog.askdirectory(title=f"选择 {len(records)} 项资料的导出位置")
        if not folder:
            return
        vault_transfers.start_export(self, records, Path(folder))

    def delete_selected(self) -> None:
        records = self.action_records()
        if not records:
            return
        pending_cleanup = 0
        if not all(rec.get("deleted") for rec in records):
            if not messagebox.askyesno(APP_NAME, f"将选中的 {len(records)} 项资料移到回收站？"):
                return
            self.move_records_to_recycle_bin(records)
            for rec in records:
                self.add_history("删除", rec.get("name"), detail="移到回收站", save=False)
            self.save_records()
        else:
            if not messagebox.askyesno(APP_NAME, f"永久删除选中的 {len(records)} 项资料？此操作无法恢复。"):
                return
            try:
                pending_cleanup = self.permanently_delete_records(records)
                for rec in records:
                    self.add_history("删除", rec.get("name"), detail="永久删除", save=False)
                self.save_records()
            except Exception as exc:
                messagebox.showerror(APP_NAME, f"永久删除失败，资料未被删除：{exc}")
                return
        self.checked_ids.difference_update(rec["id"] for rec in records)
        self.selected_id = None
        self.refresh_list()
        if pending_cleanup:
            messagebox.showwarning(APP_NAME, f"资料已从保险柜删除；{pending_cleanup} 个底层文件将在下次启动时继续清理。")

    def generate_new_one_time_key(self) -> None:
        if not self.session:
            return
        if self.session.unlock_method != "主密码":
            messagebox.showwarning(APP_NAME, "只有使用主密码解锁后，才能生成新的一次性密钥。")
            return
        code = make_one_time_key()
        salt = secrets.token_bytes(16)
        one_key = derive_key(code, salt)
        self.config["one_time"] = {
            "valid": True,
            "created_at": now_text(),
            "salt": b64(salt),
            "wrap": encrypt_bytes(one_key, self.session.master_key, "wrap-master"),
            "display": encrypt_bytes(self.session.master_key, code.encode("ascii"), "one-time-display"),
        }
        self.save_config()
        self.confirm_new_key(code, first_time=False)
        self.key_revealed = False
        self.update_key_display()

    def cleanup_temp(self, strict: bool = False) -> list[Path]:
        with getattr(self, "_preview_disk_lock", None) or threading.Lock():
            self._thumbnail_epoch = getattr(self, "_thumbnail_epoch", 0) + 1
            if hasattr(self, "_thumbnail_jobs"):
                self._thumbnail_jobs.clear()
            return self._cleanup_temp_files(strict)

    def _cleanup_temp_files(self, strict: bool) -> list[Path]:
        failures: list[Path] = []
        if TEMP_PATH.exists():
            for item in TEMP_PATH.iterdir():
                try:
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
                except OSError:
                    failures.append(item)
        TEMP_PATH.mkdir(parents=True, exist_ok=True)
        if strict and failures:
            raise RuntimeError("无法清理临时文件，请先关闭仍在使用保险柜资料的系统程序。")
        return failures

    def lock_now(self) -> bool:
        if getattr(self, "_transfer_active", False):
            messagebox.showwarning(APP_NAME, "资料正在传输，请等待完成后再上锁。")
            return False
        if getattr(self, "_open_in_progress", False):
            messagebox.showwarning(APP_NAME, "文件正在打开，请等待完成后再上锁。")
            return False
        try:
            self.cleanup_temp(strict=True)
        except RuntimeError as exc:
            messagebox.showerror(APP_NAME, f"暂时无法上锁：{exc}")
            return False
        self.add_history("上锁", result="成功", save=False)
        try:
            self.save_records()
        except Exception as exc:
            if self.history and self.history[-1].get("action") == "上锁":
                self.history.pop()
            messagebox.showerror(APP_NAME, f"暂时无法上锁：无法保存安全记录：{exc}")
            return False
        self.show_locked_screen()
        return True

    def auto_lock_tick(self) -> None:
        if self.session and not self._transfer_active and not self.root.grab_current() and (time.time() - self.last_activity) * 1000 > AUTO_LOCK_MS:
            if self.lock_now():
                messagebox.showinfo(APP_NAME, "长时间无操作，保险柜已自动上锁。")
        self.root.after(15000, self.auto_lock_tick)

    def close_app(self) -> None:
        if getattr(self, "_transfer_active", False):
            messagebox.showwarning(APP_NAME, "资料正在传输，请等待完成后再退出。")
            return
        if getattr(self, "_open_in_progress", False):
            messagebox.showwarning(APP_NAME, "文件正在打开，请等待完成后再关闭保险柜。")
            return
        if self.session:
            self.save_records()
        try:
            self.cleanup_temp(strict=True)
        except RuntimeError as exc:
            messagebox.showerror(APP_NAME, f"暂时无法安全关闭：{exc}")
            return
        self.disable_windows_drop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    try:
        vault_instance.run_single_instance(ROOT_DIR, VaultApp)
    except (OSError, ValueError) as exc:
        messagebox.showerror(APP_NAME, f"无法打开保险柜。请检查数据目录和读写权限。\n{exc}")
