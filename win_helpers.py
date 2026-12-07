"""
Windows integration helpers for DeskAura:
- AppUserModelID & explicit taskbar/window HICON assignment
- High-resolution icon extraction (.url, .lnk, .exe, folders, files) with alpha
- Show-Desktop-resilient Desktop Z-order management
- Windows 10/11 Taskbar transparency/acrylic/blur via SetWindowCompositionAttribute
- Windows Task Manager Startup Apps registry sync (Run + StartupApproved)
- Console-free process launching
"""
import configparser
import ctypes
import ctypes.wintypes as w
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QFileInfo, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QFileIconProvider

APP_NAME = "DeskAura"
OLD_APP_NAME = "FloatDock"
APP_USER_MODEL_ID = "DeskAura.DesktopStudio.2"
IS_FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) if IS_FROZEN else Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
LAUNCHER_EXE = Path(sys.executable) if IS_FROZEN else (APP_DIR / "DeskAura.exe")
ICON_ICO = ASSETS_DIR / "deskaura.ico"

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
APPROVED_ON = b"\x02\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
APPROVED_OFF = b"\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"

# Win32 constants
HWND_TOP = 0
HWND_BOTTOM = 1
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SW_SHOWNOACTIVATE = 4
WM_SETICON = 0x0080
WM_MOUSEACTIVATE = 0x0021
WM_WINDOWPOSCHANGING = 0x0046
ICON_SMALL = 0
ICON_BIG = 1
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
MA_NOACTIVATE = 3
GWL_EXSTYLE = -20
GWL_STYLE = -16
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
WS_MINIMIZE = 0x20000000
GW_HWNDPREV = 3

# Taskbar composition constants
WCA_ACCENT_POLICY = 19
ACCENT_DISABLED = 0
ACCENT_ENABLE_GRADIENT = 1
ACCENT_ENABLE_TRANSPARENTGRADIENT = 2
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4


class WINDOWPOS(ctypes.Structure):
    _fields_ = [
        ("hwnd", w.HWND),
        ("hwndInsertAfter", w.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", ctypes.c_uint),
    ]


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint32),
        ("AnimationId", ctypes.c_int),
    ]


class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


class BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", ctypes.c_long),
        ("bmWidth", ctypes.c_long),
        ("bmHeight", ctypes.c_long),
        ("bmWidthBytes", ctypes.c_long),
        ("bmPlanes", ctypes.c_ushort),
        ("bmBitsPixel", ctypes.c_ushort),
        ("bmBits", ctypes.c_void_p),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", w.DWORD),
        ("biWidth", w.LONG),
        ("biHeight", w.LONG),
        ("biPlanes", w.WORD),
        ("biBitCount", w.WORD),
        ("biCompression", w.DWORD),
        ("biSizeImage", w.DWORD),
        ("biXPelsPerMeter", w.LONG),
        ("biYPelsPerMeter", w.LONG),
        ("biClrUsed", w.DWORD),
        ("biClrImportant", w.DWORD),
    ]


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


_IID_SHELL_IMAGE_FACTORY = _GUID(
    0xBCC18B79, 0xBA16, 0x442F, (ctypes.c_ubyte * 8)(0x80, 0xC4, 0x8A, 0x59, 0xC3, 0x0C, 0x46, 0x3B)
)


def set_process_app_id():
    """Set explicit AppUserModelID so Windows Taskbar uses DeskAura's icon instead of pythonw.exe."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass


def apply_window_icon(hwnd: int):
    """Force Win32 WM_SETICON on a window so Taskbar & Alt+Tab show deskaura.ico."""
    if sys.platform != "win32" or not hwnd or not ICON_ICO.exists():
        return
    try:
        user32 = ctypes.windll.user32
        ico_path = str(ICON_ICO)
        h_small = user32.LoadImageW(0, ico_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        h_big = user32.LoadImageW(0, ico_path, IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
        if h_small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
        if h_big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
    except Exception:
        pass


def apply_titlebar_theme(hwnd: int, dark: bool):
    """Paint the native window title bar dark or light (Windows 10 2004+)."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE, pre-20H1 fallback
            hr = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if hr == 0:
                return
    except Exception:
        pass


def get_app_icon() -> QIcon:
    """Return DeskAura's icon from assets/deskaura.ico or a guaranteed programmatic QIcon."""
    for candidate in (
        ICON_ICO,
        APP_DIR / "deskaura.ico",
        Path(sys.executable).parent / "assets" / "deskaura.ico",
        Path(sys.executable).parent / "deskaura.ico",
        Path(sys.executable).parent / "_internal" / "deskaura.ico",
    ):
        if candidate.exists():
            ic = QIcon(str(candidate))
            if not ic.isNull() and not ic.pixmap(32, 32).isNull():
                return ic
    ic = QIcon()
    for sz in (16, 24, 32, 48, 64, 128):
        pm = QPixmap(sz, sz)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        m = sz * 0.06
        r = sz * 0.26
        grad = QLinearGradient(0, 0, sz, sz)
        grad.setColorAt(0.0, QColor("#0EA5E9"))
        grad.setColorAt(0.45, QColor("#4F46E5"))
        grad.setColorAt(1.0, QColor("#9333EA"))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(m, m, sz - 2 * m, sz - 2 * m), r, r)
        p.setBrush(QColor(255, 255, 255, 62))
        p.drawRoundedRect(QRectF(sz * 0.14, sz * 0.65, sz * 0.72, sz * 0.20), sz * 0.09, sz * 0.09)
        for fx, fy, fs, col in ((0.22, 0.41, 0.15, "#38BDF8"), (0.41, 0.30, 0.19, "#F472B6"), (0.64, 0.41, 0.15, "#34D399")):
            ds = sz * fs
            p.setBrush(QColor(col))
            p.drawRoundedRect(QRectF(sz * fx, sz * fy, ds, ds), ds * 0.3, ds * 0.3)
        p.end()
        ic.addPixmap(pm)
    return ic


def _hbitmap_to_pixmap(hbmp: int) -> QPixmap:
    if not hbmp:
        return QPixmap()
    gdi32 = ctypes.windll.gdi32
    user32 = ctypes.windll.user32
    bm = BITMAP()
    if not gdi32.GetObjectW(w.HBITMAP(hbmp), ctypes.sizeof(bm), ctypes.byref(bm)):
        return QPixmap()
    width, height = bm.bmWidth, abs(bm.bmHeight)
    if width <= 0 or height <= 0:
        return QPixmap()

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = width
    bmi.biHeight = -height
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    buf = (ctypes.c_ubyte * (width * height * 4))()
    hdc = user32.GetDC(None)
    try:
        rows = gdi32.GetDIBits(hdc, w.HBITMAP(hbmp), 0, height, buf, ctypes.byref(bmi), 0)
    finally:
        user32.ReleaseDC(None, hdc)

    if rows == 0:
        return QPixmap()

    raw = bytes(buf)
    has_alpha = any(raw[3::4])
    fmt = QImage.Format_ARGB32 if has_alpha else QImage.Format_RGB32
    img = QImage(raw, width, height, width * 4, fmt).copy()
    return QPixmap.fromImage(img)


def _extract_icon_from_binary(path: str, index: int = 0) -> QPixmap:
    if sys.platform != "win32":
        return QPixmap()
    h_large = (w.HICON * 1)()
    cnt = ctypes.windll.shell32.ExtractIconExW(path, int(index), h_large, None, 1)
    if cnt > 0 and h_large[0]:
        try:
            img = QImage.fromHICON(int(h_large[0]))
            if not img.isNull():
                return QPixmap.fromImage(img)
        finally:
            ctypes.windll.user32.DestroyIcon(h_large[0])
    return QPixmap()


def _extract_shell_pixmap(path: str, size: int = 256) -> QPixmap:
    if sys.platform != "win32":
        return QPixmap()
    try:
        ctypes.windll.ole32.CoInitialize(None)
        ptr = ctypes.c_void_p()
        hr = ctypes.windll.shell32.SHCreateItemFromParsingName(
            os.path.normpath(path),
            None,
            ctypes.byref(_IID_SHELL_IMAGE_FACTORY),
            ctypes.byref(ptr),
        )
        if hr != 0 or not ptr.value:
            return QPixmap()
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        get_image = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, _SIZE, ctypes.c_int, ctypes.POINTER(w.HBITMAP)
        )(vtbl[3])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
        try:
            hbmp = w.HBITMAP()
            hr2 = get_image(ptr, _SIZE(size, size), 0x01 | 0x04, ctypes.byref(hbmp))
            if hr2 == 0 and hbmp.value:
                try:
                    return _hbitmap_to_pixmap(int(hbmp.value))
                finally:
                    ctypes.windll.gdi32.DeleteObject(hbmp)
        finally:
            release(ptr)
    except Exception:
        pass
    return QPixmap()


def _extract_url_icon(url_path: str) -> QPixmap:
    cp = configparser.ConfigParser(interpolation=None)
    for enc in ("utf-8-sig", "cp1252", "utf-16"):
        try:
            cp.read(url_path, encoding=enc)
            if cp.has_section("InternetShortcut"):
                break
        except Exception:
            continue
    if not cp.has_section("InternetShortcut"):
        return QPixmap()
    sec = cp["InternetShortcut"]
    icon_file = os.path.expandvars(sec.get("iconfile", "").strip().strip('"'))
    if not icon_file or not os.path.exists(icon_file):
        return QPixmap()
    ext = Path(icon_file).suffix.lower()
    if ext in (".ico", ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".svg"):
        pm = QIcon(icon_file).pixmap(256, 256)
        if not pm.isNull():
            return pm
    try:
        idx = int(sec.get("iconindex", "0") or 0)
    except ValueError:
        idx = 0
    return _extract_icon_from_binary(icon_file, idx)


def _fallback_badge_pixmap(label: str) -> QPixmap:
    pm = QPixmap(128, 128)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    grad = QLinearGradient(0, 0, 128, 128)
    grad.setColorAt(0.0, QColor("#3B82F6"))
    grad.setColorAt(1.0, QColor("#6366F1"))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawRoundedRect(QRectF(8, 8, 112, 112), 28, 28)
    p.setPen(QColor("#FFFFFF"))
    font = p.font()
    font.setPixelSize(54)
    font.setBold(True)
    p.setFont(font)
    ch = (label.strip()[:1] or "?").upper()
    p.drawText(QRectF(0, 0, 128, 128), Qt.AlignCenter, ch)
    p.end()
    return pm


def extract_item_icon(path: str, custom_icon: str = "", name: str = "", provider: QFileIconProvider = None) -> QPixmap:
    if custom_icon and os.path.exists(custom_icon):
        pm = QIcon(custom_icon).pixmap(256, 256)
        if not pm.isNull():
            return pm

    ext = Path(path).suffix.lower()
    if ext == ".url" and os.path.exists(path):
        pm = _extract_url_icon(path)
        if not pm.isNull():
            return pm

    if ext in (".png", ".jpg", ".jpeg", ".ico", ".svg", ".webp", ".bmp") and os.path.exists(path):
        pm = QIcon(path).pixmap(256, 256)
        if not pm.isNull():
            return pm

    if os.path.exists(path):
        pm = _extract_shell_pixmap(path, 256)
        if not pm.isNull():
            return pm

    if provider is not None:
        pm = provider.icon(QFileInfo(path)).pixmap(256, 256)
        if not pm.isNull():
            return pm

    return _fallback_badge_pixmap(name or Path(path).stem or "A")


def launch_target(path: str):
    p = str(path)
    ext = Path(p).suffix.lower()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    si = None
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
    try:
        if ext == ".py":
            exe = Path(sys.executable).with_name("pythonw.exe")
            exe = exe if exe.exists() else Path(sys.executable)
            subprocess.Popen([str(exe), p], cwd=str(Path(p).parent), creationflags=flags, startupinfo=si)
        elif ext == ".ps1":
            subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File", p],
                cwd=str(Path(p).parent),
                creationflags=flags,
                startupinfo=si,
            )
        elif ext in (".bat", ".cmd"):
            subprocess.Popen(["cmd.exe", "/c", p], cwd=str(Path(p).parent), creationflags=flags, startupinfo=si)
        elif hasattr(os, "startfile"):
            os.startfile(p)
        else:
            subprocess.Popen(["xdg-open", p])
    except Exception as e:
        print(f"[{APP_NAME}] failed to launch {p}: {e}")


# ---------- Desktop Z-order (resilient to Win+D / Show Desktop button) ----------
def find_desktop_host() -> int:
    """Locate the Windows desktop window (WorkerW or Progman hosting SHELLDLL_DefView)."""
    if sys.platform != "win32":
        return 0
    user32 = ctypes.windll.user32
    progman = user32.FindWindowW("Progman", None)
    if progman and user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None):
        return progman

    found = [0]

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def _enum_cb(hwnd, _):
        if user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None):
            found[0] = hwnd
            return False
        return True

    user32.EnumWindows(_enum_cb, 0)
    return found[0] or progman or 0


def _is_window_cloaked(hwnd: int) -> bool:
    try:
        cloaked = ctypes.c_int(0)
        hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            w.HWND(hwnd), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
        )
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def has_open_app_windows(exclude_hwnd: int = 0) -> bool:
    """Return True if any normal non-minimized, non-cloaked application window is visible."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    found = [False]
    ignore_classes = {
        "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
        "NotifyIconOverflowWindow", "Windows.UI.Core.CoreWindow",
    }

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def _cb(hwnd, _):
        if hwnd == exclude_hwnd:
            return True
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        if ex & WS_EX_TOOLWINDOW:
            return True
        if _is_window_cloaked(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value in ignore_classes:
            return True
        rc = w.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            if (rc.right - rc.left) > 20 and (rc.bottom - rc.top) > 20:
                found[0] = True
                return False
        return True

    user32.EnumWindows(_cb, 0)
    return found[0]


def sync_desktop_zorder(dock_hwnd: int):
    """
    Keep the dock immediately ABOVE the desktop wallpaper/icons (never behind Progman/WorkerW),
    even when clicking on an empty area of the desktop, while staying BELOW all visible open app windows.
    """
    if sys.platform != "win32" or not dock_hwnd:
        return
    user32 = ctypes.windll.user32
    if user32.IsIconic(dock_hwnd):
        user32.ShowWindow(dock_hwnd, SW_SHOWNOACTIVATE)

    desktop = find_desktop_host()
    if not desktop:
        return

    skip_classes = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}

    # Walk upward from desktop_hwnd to find the lowest visible, non-minimized, non-cloaked app window
    target = user32.GetWindow(desktop, GW_HWNDPREV)
    while target:
        if target != dock_hwnd and user32.IsWindowVisible(target) and not user32.IsIconic(target):
            ex = user32.GetWindowLongPtrW(target, GWL_EXSTYLE)
            if not (ex & WS_EX_TOPMOST) and not _is_window_cloaked(target):
                buf = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(target, buf, 64)
                if buf.value not in skip_classes:
                    rc = w.RECT()
                    if user32.GetWindowRect(target, ctypes.byref(rc)):
                        if (rc.right - rc.left) > 20 and (rc.bottom - rc.top) > 20:
                            break
        target = user32.GetWindow(target, GW_HWNDPREV)

    if target:
        if user32.GetWindow(desktop, GW_HWNDPREV) == dock_hwnd and user32.GetWindow(dock_hwnd, GW_HWNDPREV) == target:
            return
        insert_after = target
    else:
        if user32.GetWindow(desktop, GW_HWNDPREV) == dock_hwnd:
            return
        insert_after = HWND_TOP

    user32.SetWindowPos(
        dock_hwnd, insert_after, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
    )


def apply_window_layer(hwnd: int, layer_mode: str):
    if sys.platform != "win32" or not hwnd:
        return
    user32 = ctypes.windll.user32
    ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    if layer_mode == "desktop":
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        sync_desktop_zorder(hwnd)
    elif layer_mode == "top":
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (ex_style | WS_EX_TOOLWINDOW) & ~WS_EX_NOACTIVATE)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    else:  # autohide
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


# ---------- Windows Taskbar Transparency (TranslucentTB-style) ----------
def _set_window_accent(hwnd: int, state: int, flags: int, abgr: int):
    try:
        set_wca = ctypes.windll.user32.SetWindowCompositionAttribute
    except AttributeError:
        return
    policy = ACCENT_POLICY(state, flags, abgr, 0)
    data = WINDOWCOMPOSITIONATTRIBDATA(
        WCA_ACCENT_POLICY, ctypes.pointer(policy), ctypes.sizeof(policy)
    )
    set_wca(w.HWND(hwnd), ctypes.byref(data))


def _taskbar_hwnds() -> list[int]:
    if sys.platform != "win32":
        return []
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def _cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            found.append(hwnd)
        return True

    user32.EnumWindows(_cb, 0)
    return found


def has_maximized_window() -> bool:
    """Return True if any visible normal app window is currently maximized."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    res = [False]

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def _cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        if user32.IsZoomed(hwnd):
            buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, buf, 64)
            if buf.value not in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                res[0] = True
                return False
        return True

    user32.EnumWindows(_cb, 0)
    return res[0]


def _color_to_abgr(hex_rgb: str, alpha_pct: int) -> int:
    c = QColor(hex_rgb)
    if not c.isValid():
        c = QColor("#000000")
    a = max(0, min(255, int(round(alpha_pct * 2.55))))
    return (a << 24) | (c.blue() << 16) | (c.green() << 8) | c.red()


TAP_DLL = APP_DIR / "DeskAuraTaskbarTAP.dll"
_CLSID_DESKAURA_TAP = _GUID(
    0x8E4B7F2A, 0x3C1D, 0x4E9A, (ctypes.c_ubyte * 8)(0x9B, 0x01, 0x7D, 0x2F, 0x4A, 0x1C, 0x88, 0x02)
)
_last_tap_state = None
import threading
_tap_lock = threading.Lock()


def _color_to_aarrggbb(hex_rgb: str, alpha_pct: int) -> str:
    c = QColor(hex_rgb)
    if not c.isValid():
        c = QColor("#000000")
    a = max(0, min(255, int(round(alpha_pct * 2.55))))
    return f"#{a:02X}{c.red():02X}{c.green():02X}{c.blue():02X}"


def _inject_taskbar_tap(cfg: dict):
    """Inject DeskAuraTaskbarTAP.dll into explorer.exe to clear Windows 11 XAML TaskbarFrame."""
    global _last_tap_state
    if sys.platform != "win32" or not TAP_DLL.exists():
        return
    with _tap_lock:
        enabled = bool(cfg.get("tb_enabled", True))
        mode = cfg.get("tb_mode", "clear")
        alpha_pct = int(cfg.get("tb_opacity", 0))
        color_hex = cfg.get("tb_color", "#000000")
        state_key = (enabled, mode, alpha_pct, color_hex)
        if state_key == _last_tap_state:
            return
        _last_tap_state = state_key

        state_file = Path(os.getenv("LOCALAPPDATA", "")) / APP_NAME / "tb_state.txt"
        try:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            xaml_color = "#00000000" if mode in ("clear", "acrylic", "blur") else _color_to_aarrggbb(color_hex, alpha_pct)
            state_file.write_text(f"{1 if enabled else 0} {xaml_color}\n", encoding="utf-8")
        except Exception:
            pass

        hwnds = _taskbar_hwnds()
        if not hwnds:
            return
        pid = w.DWORD(0)
        ctypes.windll.user32.GetWindowThreadProcessId(w.HWND(hwnds[0]), ctypes.byref(pid))
        if not pid.value:
            return

        try:
            ctypes.windll.ole32.CoInitialize(None)
            xaml_dll = ctypes.WinDLL("Windows.UI.Xaml.dll")
            init_tap = xaml_dll.InitializeXamlDiagnosticsEx
            init_tap.argtypes = [
                w.LPCWSTR,
                w.DWORD,
                w.LPCWSTR,
                w.LPCWSTR,
                ctypes.POINTER(_GUID),
                w.LPCWSTR,
            ]
            init_tap.restype = ctypes.c_long
        except Exception:
            return

        dll_path = str(TAP_DLL)
        try:
            local_tap = Path(os.getenv("LOCALAPPDATA", "")) / APP_NAME / "DeskAuraTaskbarTAP_v2.dll"
            local_tap.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            if not local_tap.exists() or local_tap.stat().st_size != TAP_DLL.stat().st_size:
                shutil.copy2(TAP_DLL, local_tap)
            dll_path = str(local_tap)
        except Exception:
            pass
        for idx in range(1, 20):
            hr = init_tap(
                f"VisualDiagConnection{idx}",
                pid.value,
                "",
                dll_path,
                ctypes.byref(_CLSID_DESKAURA_TAP),
                "",
            )
            if hr == 0:
                break


def apply_taskbar_style(cfg: dict, async_tap: bool = True):
    """Apply standalone Windows 10/11 taskbar transparency/blur/tint."""
    if sys.platform != "win32":
        return

    if async_tap:
        import threading
        threading.Thread(target=_inject_taskbar_tap, args=(dict(cfg),), daemon=True).start()
    else:
        _inject_taskbar_tap(cfg)

    hwnds = _taskbar_hwnds()
    if not hwnds:
        return

    if not cfg.get("tb_enabled", True):
        for h in hwnds:
            _set_window_accent(h, ACCENT_DISABLED, 0, 0)
        return

    mode = cfg.get("tb_mode", "clear")
    if cfg.get("tb_dynamic_max", False) and has_maximized_window():
        mode = cfg.get("tb_max_mode", "acrylic")

    alpha_pct = int(cfg.get("tb_opacity", 0))
    color_hex = cfg.get("tb_color", "#000000")

    if mode == "clear":
        state = ACCENT_ENABLE_TRANSPARENTGRADIENT
        flags = 2
        abgr = _color_to_abgr(color_hex, alpha_pct)
    elif mode == "acrylic":
        state = ACCENT_ENABLE_ACRYLICBLURBEHIND
        flags = 2
        abgr = _color_to_abgr(color_hex, max(5, alpha_pct))
    elif mode == "blur":
        state = ACCENT_ENABLE_BLURBEHIND
        flags = 2
        abgr = _color_to_abgr(color_hex, alpha_pct)
    elif mode == "opaque":
        state = ACCENT_ENABLE_GRADIENT
        flags = 2
        abgr = _color_to_abgr(color_hex, max(60, alpha_pct))
    else:
        state = ACCENT_DISABLED
        flags = 0
        abgr = 0

    for h in hwnds:
        _set_window_accent(h, state, flags, abgr)


def _system_is_light_theme() -> bool:
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as k:
            val, _ = winreg.QueryValueEx(k, "SystemUsesLightTheme")
            return int(val) == 1
    except Exception:
        return False


def restore_taskbar_default():
    global _last_tap_state
    if sys.platform != "win32":
        return
    _last_tap_state = None
    _inject_taskbar_tap({"tb_enabled": False, "tb_mode": "normal", "tb_opacity": 0, "tb_color": "#000000"})
    # Apply native Windows 11 acrylic tint so taskbar never turns solid black
    tint = 0xD9F3F3F3 if _system_is_light_theme() else 0xD91E1E1E
    for h in _taskbar_hwnds():
        _set_window_accent(h, ACCENT_ENABLE_ACRYLICBLURBEHIND, 2, tint)


# ---------- Startup & Task Manager Sync ----------
def startup_command() -> str:
    if IS_FROZEN:
        return f'"{sys.executable}"'
    if LAUNCHER_EXE.exists():
        return f'"{LAUNCHER_EXE}"'
    exe = Path(sys.executable).with_name("pythonw.exe")
    exe = exe if exe.exists() else Path(sys.executable)
    return f'"{exe}" "{APP_DIR / "deskaura.py"}"'


def cleanup_old_startup_entry():
    """Remove legacy FloatDock startup entry so Task Manager shows only DeskAura."""
    if sys.platform != "win32":
        return
    import winreg
    for key_path in (RUN_KEY, APPROVED_KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, OLD_APP_NAME)
        except Exception:
            pass


def autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
    except Exception:
        return False

    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as k:
            data, _ = winreg.QueryValueEx(k, APP_NAME)
            if isinstance(data, (bytes, bytearray)) and len(data) >= 1:
                return (data[0] % 2) == 0
    except FileNotFoundError:
        return True
    except Exception:
        pass
    return True


def set_autostart(on: bool):
    if sys.platform != "win32":
        return
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, startup_command())
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_BINARY, APPROVED_ON if on else APPROVED_OFF)
    except Exception as e:
        print(f"[{APP_NAME}] autostart update failed: {e}")
