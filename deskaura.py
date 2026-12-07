"""
DeskAura - Desktop Dock & Windows Taskbar Studio.

Run silently:  DeskAura.exe   (or: pythonw deskaura.py)
Config:        %APPDATA%\\DeskAura\\config.json
"""
import ctypes
import json
import math
import os
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QFontMetrics, QPainter, QPalette, QPen
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFileIconProvider, QMenu, QSystemTrayIcon, QWidget,
)

from settings_ui import SettingsWindow, shape_icon_pixmap
import theme
from win_helpers import (
    APP_NAME, HWND_BOTTOM, MA_NOACTIVATE, OLD_APP_NAME, SWP_NOZORDER,
    WINDOWPOS, WM_MOUSEACTIVATE, WM_WINDOWPOSCHANGING,
    apply_taskbar_style, apply_window_layer, autostart_enabled,
    cleanup_old_startup_entry, extract_item_icon, get_app_icon,
    has_open_app_windows, launch_target, restore_taskbar_default,
    set_autostart, set_process_app_id, startup_command, sync_desktop_zorder,
)

CFG_DIR = Path(os.getenv("APPDATA", Path.home())) / APP_NAME
CFG_FILE = CFG_DIR / "config.json"
OLD_CFG_FILE = Path(os.getenv("APPDATA", Path.home())) / OLD_APP_NAME / "config.json"
IPC_NAME = "DeskAura_SingleInstance_IPC"

DEFAULTS = {
    "items": [],
    "startup_scripts": [],
    "dock_enabled": True,
    "show_empty_hint": True,
    "icon_size": 48,
    "icon_roundness": 26,
    "icon_tile": "none",       # none | dark | light | frost
    "max_scale": 1.25,
    "hover_zoom_enabled": True,
    "gap": 12,
    "edge_margin": 18,
    "edge_align": 50,
    "position": "bottom",      # bottom | top | left | right | free
    "free_pos": None,
    "screen_index": 0,
    "layer_mode": "desktop",   # desktop | top | autohide
    "lock_position": False,
    "theme": "system",         # system | dark | light
    "bg_style": "auto",        # auto | none | dark_glass | light_glass | midnight
    "bg_opacity": 55,
    "corner_radius": 20,
    "show_tooltips": True,
    "tooltip_shape": "pill",   # pill | rounded | sharp
    "tooltip_bg": "auto",      # auto | dark | light | accent | none
    "tooltip_opacity": 90,
    # Taskbar Aura settings
    "tb_enabled": True,
    "tb_mode": "clear",        # clear | acrylic | blur | opaque
    "tb_opacity": 0,
    "tb_color": "#000000",
    "tb_dynamic_max": False,
    "tb_max_mode": "acrylic",
}


def sanitize_cfg(cfg: dict) -> dict:
    merged = dict(DEFAULTS)
    merged.update(cfg)

    try:
        sz = int(merged.get("icon_size", 48))
    except Exception:
        sz = 48
    merged["icon_size"] = 48 if sz < 16 else max(28, min(96, sz))

    try:
        rnd = int(merged.get("icon_roundness", 26))
    except Exception:
        rnd = 26
    merged["icon_roundness"] = max(0, min(50, rnd))

    if merged.get("icon_tile") not in ("none", "dark", "light", "frost"):
        merged["icon_tile"] = "none"

    try:
        ms = float(merged.get("max_scale", 1.25))
    except Exception:
        ms = 1.25
    merged["max_scale"] = 1.25 if ms < 1.0 else max(1.0, min(1.8, ms))

    try:
        gap = int(merged.get("gap", 12))
    except Exception:
        gap = 12
    merged["gap"] = max(2, min(32, gap))

    try:
        em = int(merged.get("edge_margin", 18))
    except Exception:
        em = 18
    merged["edge_margin"] = max(0, min(120, em))

    try:
        ea = int(merged.get("edge_align", 50))
    except Exception:
        ea = 50
    merged["edge_align"] = max(0, min(100, ea))

    if merged.get("position") not in ("bottom", "top", "left", "right", "free"):
        merged["position"] = "bottom"
    if merged.get("layer_mode") not in ("desktop", "top", "autohide"):
        merged["layer_mode"] = "desktop"
    if merged.get("theme") not in theme.THEME_PREFS:
        merged["theme"] = "system"
    if merged.get("bg_style") not in ("auto", "none", "dark_glass", "light_glass", "midnight"):
        merged["bg_style"] = "auto"
    if merged.get("tb_mode") not in ("clear", "acrylic", "blur", "opaque"):
        merged["tb_mode"] = "clear"
    return merged


def load_cfg() -> dict:
    source = CFG_FILE if CFG_FILE.exists() else (OLD_CFG_FILE if OLD_CFG_FILE.exists() else None)
    if source:
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
            return sanitize_cfg(raw)
        except Exception:
            pass
    return dict(DEFAULTS)


def save_cfg(cfg: dict):
    CFG_DIR.mkdir(parents=True, exist_ok=True)
    CFG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


class ModernDockTooltip(QWidget):
    """Sleek Windows 11-inspired floating pill label shown when hovering dock icons."""

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        self._layer_mode = None
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._text = ""
        self._apply_flags(cfg.get("layer_mode", "desktop"))

    def _apply_flags(self, layer_mode: str):
        if layer_mode == self._layer_mode:
            return
        self._layer_mode = layer_mode
        base = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint
        if layer_mode != "desktop":
            base |= Qt.WindowStaysOnTopHint
        was_vis = self.isVisible()
        self.setWindowFlags(base)
        if was_vis:
            self.show()

    def _sync_zorder(self, dock_hwnd: int):
        if sys.platform != "win32" or not dock_hwnd or self._layer_mode != "desktop":
            return
        user32 = ctypes.windll.user32
        tt_hwnd = int(self.winId())
        # Place tooltip immediately above dock_hwnd (below any app window covering the dock)
        prev = user32.GetWindow(dock_hwnd, 3)  # GW_HWNDPREV
        if prev == tt_hwnd:
            return
        while prev == tt_hwnd:
            prev = user32.GetWindow(prev, 3)
        insert_after = prev if prev else 0  # HWND_TOP if dock is at top of non-topmost band
        user32.SetWindowPos(tt_hwnd, insert_after, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def show_for_rect(self, text: str, icon_global_rect: QRectF, position: str, dock_hwnd: int = 0):
        if not text:
            self.hide()
            return
        self._apply_flags(self.cfg.get("layer_mode", "desktop"))
        self._text = text
        f = self.font()
        f.setFamily("Segoe UI")
        f.setPointSize(9)
        f.setWeight(QFont.Weight.DemiBold) if hasattr(QFont, "Weight") else f.setBold(True)
        self.setFont(f)
        fm = QFontMetrics(f)
        tw = fm.horizontalAdvance(text) + 26
        th = fm.height() + 14
        self.resize(tw, th)

        gap = 10
        if position == "top":
            x = int(icon_global_rect.center().x() - tw / 2)
            y = int(icon_global_rect.bottom() + gap)
        elif position == "left":
            x = int(icon_global_rect.right() + gap)
            y = int(icon_global_rect.center().y() - th / 2)
        elif position == "right":
            x = int(icon_global_rect.left() - tw - gap)
            y = int(icon_global_rect.center().y() - th / 2)
        else:
            x = int(icon_global_rect.center().x() - tw / 2)
            y = int(icon_global_rect.top() - th - gap)

        scr = QApplication.primaryScreen().availableGeometry()
        x = max(scr.x() + 6, min(scr.right() - tw - 6, x))
        y = max(scr.y() + 6, min(scr.bottom() - th - 6, y))
        self.move(x, y)
        if not self.isVisible():
            self.show()
        self._sync_zorder(dock_hwnd)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = self.cfg.get("tooltip_shape", "pill")
        bg_mode = self.cfg.get("tooltip_bg", "auto")
        alpha = int(max(20, min(100, int(self.cfg.get("tooltip_opacity", 90)))) * 2.55)

        rad = self.height() / 2.0 if shape == "pill" else (10.0 if shape == "rounded" else 4.0)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)

        if bg_mode == "none":
            p.setPen(QColor(0, 0, 0, 180))
            p.drawText(self.rect().adjusted(1, 1, 1, 1), Qt.AlignCenter, self._text)
            p.setPen(QColor(255, 255, 255) if theme.is_dark() else QColor(15, 23, 42))
            p.drawText(self.rect(), Qt.AlignCenter, self._text)
            return

        if bg_mode == "dark":
            bg = QColor(16, 20, 30, alpha)
            border = QColor(255, 255, 255, 42)
            fg = QColor(248, 250, 252)
        elif bg_mode == "light":
            bg = QColor(248, 250, 252, alpha)
            border = QColor(15, 23, 42, 32)
            fg = QColor(15, 23, 42)
        elif bg_mode == "accent":
            bg = QColor(37, 99, 235, alpha)
            border = QColor(147, 197, 253, 95)
            fg = QColor(255, 255, 255)
        else:
            bg = theme.color("tooltip_bg")
            bg.setAlpha(alpha)
            border = theme.color("tooltip_border")
            fg = theme.color("tooltip_fg")

        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(r, rad, rad)
        p.setPen(fg)
        p.drawText(self.rect(), Qt.AlignCenter, self._text)


class Dock(QWidget):
    """Floating desktop dock with rounded icons, modern tooltip, and Show-Desktop resilience."""

    def __init__(self, cfg: dict, on_open_settings, on_sync_settings, on_quit):
        super().__init__()
        self.cfg = cfg
        self.on_open_settings = on_open_settings
        self.on_sync_settings = on_sync_settings
        self.on_quit = on_quit

        self.provider = QFileIconProvider()
        self.pixmaps = []
        self.scales = []
        self.rects = []
        self.mouse_axis = None
        self.hover_idx = None
        self.tooltip = ModernDockTooltip(cfg)

        self._press_global: QPoint | None = None
        self._press_win_pos: QPoint | None = None
        self._dragging = False
        self._press_item_idx = None
        self._hide_progress = 0.0
        self._apps_open = False

        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self._apply_window_flags()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

        # Keep desktop Z-order intact even when clicking desktop or pressing Win+D
        self.win_sync_timer = QTimer(self)
        self.win_sync_timer.timeout.connect(self._sync_windows_shell)
        self.win_sync_timer.start(60)

        # Gentle taskbar refresh timer (prevents DWM flicker / top black glitches)
        self.tb_sync_timer = QTimer(self)
        self.tb_sync_timer.timeout.connect(lambda: apply_taskbar_style(self.cfg))
        self.tb_sync_timer.start(1500)

        # Follow the Windows light/dark preference when theme == "system"
        theme.set_active(self.cfg.get("theme", "system"))
        self.theme_timer = QTimer(self)
        self.theme_timer.timeout.connect(self._sync_theme)
        self.theme_timer.start(2500)

        self.reload()

    def _sync_theme(self):
        pref = self.cfg.get("theme", "system")
        if theme.resolve(pref) != theme.active():
            theme.apply_to_app(pref)
            self.tooltip.hide()
            self.update()
            self.on_sync_settings()

    def _sync_windows_shell(self):
        if self.cfg.get("layer_mode", "desktop") == "desktop" and self.isVisible():
            hwnd = int(self.winId())
            self._apps_open = has_open_app_windows(hwnd)
            sync_desktop_zorder(hwnd)

    def _is_vertical(self) -> bool:
        return self.cfg.get("position") in ("left", "right")

    def _effective_max_scale(self) -> float:
        if not self.cfg.get("hover_zoom_enabled", True):
            return 1.0
        return float(self.cfg.get("max_scale", 1.25))

    def _target_screen_geo(self):
        screens = QApplication.screens()
        idx = int(self.cfg.get("screen_index", 0))
        scr = screens[idx] if 0 <= idx < len(screens) else QApplication.primaryScreen()
        return scr.availableGeometry()

    def _apply_window_flags(self):
        layer = self.cfg.get("layer_mode", "desktop")
        base_flags = Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint
        if layer == "top":
            flags = base_flags | Qt.WindowStaysOnTopHint
        elif layer == "autohide":
            flags = base_flags | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        else:
            flags = base_flags | Qt.WindowDoesNotAcceptFocus
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if was_visible:
            self.show()
        apply_window_layer(int(self.winId()), layer)

    def showEvent(self, event):
        super().showEvent(event)
        apply_window_layer(int(self.winId()), self.cfg.get("layer_mode", "desktop"))

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and event_type == b"windows_generic_MSG":
            if self.cfg.get("layer_mode", "desktop") == "desktop":
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_MOUSEACTIVATE:
                    return True, MA_NOACTIVATE
        return super().nativeEvent(event_type, message)

    def reload(self):
        self.pixmaps = []
        rnd = int(self.cfg.get("icon_roundness", 26))
        tile = self.cfg.get("icon_tile", "none")
        for it in self.cfg.get("items", []):
            raw_pm = extract_item_icon(
                it.get("path", ""),
                it.get("icon", ""),
                it.get("name", ""),
                self.provider,
            )
            self.pixmaps.append(shape_icon_pixmap(raw_pm, rnd, tile, 256))
        self.scales = [1.0] * len(self.pixmaps)
        self.reposition()
        self.apply_visibility()

    def apply_visibility(self):
        enabled = bool(self.cfg.get("dock_enabled", True))
        has_items = len(self.cfg.get("items", [])) > 0
        show_empty = bool(self.cfg.get("show_empty_hint", True))
        if enabled and (has_items or show_empty):
            if not self.isVisible():
                self.show()
        else:
            self.tooltip.hide()
            if self.isVisible():
                self.hide()

    def reposition(self):
        base = int(self.cfg["icon_size"])
        gap = int(self.cfg["gap"])
        mx = self._effective_max_scale()
        n = len(self.pixmaps)
        pad = 24
        max_icon = int(math.ceil(base * mx))

        if n == 0:
            main_len = 240
            cross_len = max(56, max_icon + 20)
        else:
            extra = int(base * (mx - 1.0) * 3.0) + pad * 2
            main_len = max(180, n * base + max(0, n - 1) * gap + extra)
            cross_len = max_icon + pad

        if self._is_vertical():
            w, h = cross_len, main_len
        else:
            w, h = main_len, cross_len

        scr = self._target_screen_geo()
        pos_mode = self.cfg.get("position", "bottom")
        margin = int(self.cfg.get("edge_margin", 18))
        align = int(self.cfg.get("edge_align", 50)) / 100.0

        if pos_mode == "free" and isinstance(self.cfg.get("free_pos"), (list, tuple)) and len(self.cfg["free_pos"]) == 2:
            cx, cy = self.cfg["free_pos"]
            x = int(cx - w / 2)
            y = int(cy - h / 2)
            x = max(scr.x(), min(scr.right() - w + 1, x))
            y = max(scr.y(), min(scr.bottom() - h + 1, y))
        elif pos_mode == "top":
            x = int(scr.x() + (scr.width() - w) * align)
            y = scr.y() + margin
        elif pos_mode == "left":
            x = scr.x() + margin
            y = int(scr.y() + (scr.height() - h) * align)
        elif pos_mode == "right":
            x = scr.right() - w - margin + 1
            y = int(scr.y() + (scr.height() - h) * align)
        else:
            x = int(scr.x() + (scr.width() - w) * align)
            y = scr.bottom() - h - margin + 1

        if self.cfg.get("layer_mode") == "autohide" and self._hide_progress > 0.001:
            t = self._hide_progress
            peek = 5
            if pos_mode == "top":
                y = int(y - (h + margin - peek) * t)
            elif pos_mode == "left":
                x = int(x - (w + margin - peek) * t)
            elif pos_mode == "right":
                x = int(x + (w + margin - peek) * t)
            else:
                y = int(y + (h + margin - peek) * t)

        self.setGeometry(x, y, w, h)
        self.update()

    def apply_settings(self, layer_changed: bool = False):
        theme.set_active(self.cfg.get("theme", "system"))
        if layer_changed:
            self._apply_window_flags()
        self.reposition()
        self.apply_visibility()
        self.update()

    def _rest_centers(self) -> list[float]:
        base = int(self.cfg["icon_size"])
        gap = int(self.cfg["gap"])
        n = len(self.pixmaps)
        total = n * base + max(0, n - 1) * gap
        span = self.height() if self._is_vertical() else self.width()
        start = (span - total) / 2.0
        return [start + i * (base + gap) + base / 2.0 for i in range(n)]

    def tick(self):
        if self.cfg.get("layer_mode") == "autohide":
            cur = QCursor.pos()
            geo = self.geometry()
            scr = self._target_screen_geo()
            pos_mode = self.cfg.get("position", "bottom")
            near_edge = (
                (pos_mode == "bottom" and cur.y() >= scr.bottom() - 8)
                or (pos_mode == "top" and cur.y() <= scr.y() + 8)
                or (pos_mode == "left" and cur.x() <= scr.x() + 8)
                or (pos_mode == "right" and cur.x() >= scr.right() - 8)
            )
            should_show = near_edge or geo.adjusted(-10, -10, 10, 10).contains(cur) or self._dragging
            target_hide = 0.0 if should_show else 1.0
            if abs(target_hide - self._hide_progress) > 0.01:
                self._hide_progress += (target_hide - self._hide_progress) * 0.25
                self.reposition()
        elif self._hide_progress != 0.0:
            self._hide_progress = 0.0
            self.reposition()

        base = int(self.cfg["icon_size"])
        mx = self._effective_max_scale()
        moved = False
        if len(self.scales) != len(self.pixmaps):
            self.scales = [1.0] * len(self.pixmaps)
        for i, c in enumerate(self._rest_centers()):
            if self.mouse_axis is None or mx <= 1.001 or self._dragging:
                target = 1.0
            else:
                d = abs(self.mouse_axis - c)
                target = 1.0 + (mx - 1.0) * math.exp(-((d / (base * 1.4)) ** 2))
            new = self.scales[i] + (target - self.scales[i]) * 0.28
            if abs(new - self.scales[i]) > 0.0005:
                moved = True
            self.scales[i] = new
        if moved:
            self.update()
            self._update_tooltip()

    def _update_tooltip(self):
        if (
            self._dragging
            or not self.cfg.get("show_tooltips", True)
            or self.hover_idx is None
            or not (0 <= self.hover_idx < len(self.rects))
            or not (0 <= self.hover_idx < len(self.cfg["items"]))
        ):
            self.tooltip.hide()
            return
        if sys.platform == "win32" and self.cfg.get("layer_mode", "desktop") == "desktop":
            pt = ctypes.wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            under = ctypes.windll.user32.WindowFromPoint(pt)
            if under and under != int(self.winId()):
                self.tooltip.hide()
                return
        local_r = self.rects[self.hover_idx]
        tl = self.mapToGlobal(local_r.topLeft().toPoint())
        global_r = QRectF(tl.x(), tl.y(), local_r.width(), local_r.height())
        self.tooltip.show_for_rect(
            self.cfg["items"][self.hover_idx]["name"],
            global_r,
            self.cfg.get("position", "bottom"),
            int(self.winId()),
        )

    def _draw_backdrop(self, p: QPainter, content_rect: QRectF):
        style = self.cfg.get("bg_style", "auto")
        if style == "none" and len(self.pixmaps) > 0:
            return
        alpha = int(max(10, min(95, int(self.cfg.get("bg_opacity", 55)))) * 2.55)
        rad = float(self.cfg.get("corner_radius", 20))
        if style == "light_glass":
            fill = QColor(245, 248, 255, alpha)
            border = QColor(255, 255, 255, min(220, alpha + 40))
        elif style == "midnight":
            fill = QColor(10, 13, 22, min(240, alpha + 30))
            border = QColor(96, 165, 250, 90)
        elif style == "auto":
            fill = theme.color("glass_fill", alpha)
            border = theme.color("glass_border")
        else:
            fill = QColor(18, 22, 34, alpha if style != "none" else 135)
            border = QColor(255, 255, 255, 42)
        p.setPen(QPen(border, 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(content_rect, rad, rad)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))

        n = len(self.pixmaps)
        if n == 0:
            self.rects = []
            box = QRectF(8, 8, self.width() - 16, self.height() - 16)
            self._draw_backdrop(p, box)
            p.setPen(theme.color("dock_hint_fg"))
            f = p.font()
            f.setPointSize(9)
            p.setFont(f)
            p.drawText(box, Qt.AlignCenter, "DeskAura • Drop apps here")
            return

        base = int(self.cfg["icon_size"])
        gap = int(self.cfg["gap"])
        sizes = [base * s for s in self.scales]
        total = sum(sizes) + max(0, n - 1) * gap
        pad_bg = 10
        vertical = self._is_vertical()
        pos_mode = self.cfg.get("position", "bottom")

        self.rects = []
        if vertical:
            y = (self.height() - total) / 2.0
            max_w = max(sizes)
            anchor_left = (pos_mode == "left")
            bg_x = 8 if anchor_left else self.width() - max_w - pad_bg * 2 - 8
            bg_rect = QRectF(bg_x, y - pad_bg, max_w + pad_bg * 2, total + pad_bg * 2)
            self._draw_backdrop(p, bg_rect)
            for pm, s in zip(self.pixmaps, sizes):
                ix = (8 + pad_bg) if anchor_left else (self.width() - 8 - pad_bg - s)
                r = QRectF(ix, y, s, s)
                p.drawPixmap(r, pm, QRectF(pm.rect()))
                self.rects.append(r)
                y += s + gap
        else:
            x = (self.width() - total) / 2.0
            max_h = max(sizes)
            anchor_top = (pos_mode == "top")
            bg_y = 8 if anchor_top else self.height() - max_h - pad_bg * 2 - 8
            bg_rect = QRectF(x - pad_bg, bg_y, total + pad_bg * 2, max_h + pad_bg * 2)
            self._draw_backdrop(p, bg_rect)
            for pm, s in zip(self.pixmaps, sizes):
                iy = (8 + pad_bg) if anchor_top else (self.height() - 8 - pad_bg - s)
                r = QRectF(x, iy, s, s)
                p.drawPixmap(r, pm, QRectF(pm.rect()))
                self.rects.append(r)
                x += s + gap

    def item_at(self, pos) -> int | None:
        pt = QPointF(pos)
        for i, r in enumerate(self.rects):
            if r.contains(pt):
                return i
        return None

    def mouseMoveEvent(self, e):
        if self._press_global is not None and not self.cfg.get("lock_position", False):
            delta = e.globalPosition().toPoint() - self._press_global
            if not self._dragging and delta.manhattanLength() >= 6:
                self._dragging = True
                self.setCursor(Qt.ClosedHandCursor)
                self.tooltip.hide()
            if self._dragging and self._press_win_pos is not None:
                self.move(self._press_win_pos + delta)
                return

        self.mouse_axis = e.position().y() if self._is_vertical() else e.position().x()
        self.hover_idx = self.item_at(e.position())
        self._update_tooltip()

    def leaveEvent(self, _):
        self.mouse_axis = None
        self.hover_idx = None
        self.tooltip.hide()

    def mousePressEvent(self, e):
        i = self.item_at(e.position())
        if e.button() == Qt.LeftButton:
            self._press_global = e.globalPosition().toPoint()
            self._press_win_pos = self.pos()
            self._press_item_idx = i
            self._dragging = False
        elif e.button() == Qt.RightButton:
            self.tooltip.hide()
            self._show_context_menu(e.globalPosition().toPoint(), i)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self._dragging:
                self._dragging = False
                self.unsetCursor()
                c = self.geometry().center()
                self.cfg["position"] = "free"
                self.cfg["free_pos"] = [c.x(), c.y()]
                save_cfg(self.cfg)
                self.on_sync_settings()
            elif self._press_item_idx is not None and 0 <= self._press_item_idx < len(self.cfg["items"]):
                launch_target(self.cfg["items"][self._press_item_idx]["path"])
            self._press_global = None
            self._press_win_pos = None
            self._press_item_idx = None

    def _show_context_menu(self, global_pos: QPoint, item_idx: int | None):
        menu = QMenu(self)
        if item_idx is not None and 0 <= item_idx < len(self.cfg["items"]):
            item = self.cfg["items"][item_idx]
            act_open = menu.addAction(f"Open \"{item['name']}\"")
            act_rm = menu.addAction(f"Remove \"{item['name']}\"")
            menu.addSeparator()
        else:
            act_open = act_rm = None

        act_settings = menu.addAction("Settings...")
        act_add = menu.addAction("Add icon...")
        act_lock = QAction("Lock dock position", menu, checkable=True)
        act_lock.setChecked(bool(self.cfg.get("lock_position", False)))
        menu.addAction(act_lock)
        menu.addSeparator()
        act_quit = menu.addAction("Quit")

        chosen = menu.exec(global_pos)
        if chosen is None:
            return
        if chosen == act_open and item_idx is not None:
            launch_target(self.cfg["items"][item_idx]["path"])
        elif chosen == act_rm and item_idx is not None:
            del self.cfg["items"][item_idx]
            save_cfg(self.cfg)
            self.reload()
            self.on_sync_settings()
        elif chosen == act_settings:
            self.on_open_settings()
        elif chosen == act_add:
            f, _ = QFileDialog.getOpenFileName(None, "Add icon to dock")
            if f:
                self.add_item(f)
        elif chosen == act_lock:
            self.cfg["lock_position"] = act_lock.isChecked()
            save_cfg(self.cfg)
            self.on_sync_settings()
        elif chosen == act_quit:
            self.on_quit()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        added = False
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.add_item(url.toLocalFile(), save_and_reload=False)
                added = True
        if added:
            save_cfg(self.cfg)
            self.reload()
            self.on_sync_settings()

    def add_item(self, path: str, save_and_reload: bool = True):
        norm = os.path.normpath(path)
        name = Path(norm).stem or Path(norm).name or norm
        self.cfg["items"].append({"name": name, "path": norm})
        if save_and_reload:
            save_cfg(self.cfg)
            self.reload()
            self.on_sync_settings()


def _notify_existing_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(IPC_NAME)
    if sock.waitForConnected(250):
        sock.write(b"SHOW_SETTINGS")
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def _ensure_first_run_autostart():
    cleanup_old_startup_entry()
    if sys.platform != "win32":
        return
    try:
        import winreg
        from win_helpers import RUN_KEY
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as kw:
                winreg.SetValueEx(kw, APP_NAME, 0, winreg.REG_SZ, startup_command())
    except FileNotFoundError:
        set_autostart(True)
    except Exception:
        pass


def main():
    set_process_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(get_app_icon())

    if _notify_existing_instance():
        sys.exit(0)

    _ensure_first_run_autostart()
    cfg = load_cfg()
    save_cfg(cfg)
    theme.apply_to_app(cfg.get("theme", "system"))
    # Start taskbar transparency asynchronously right away without blocking Dock startup
    apply_taskbar_style(cfg, async_tap=True)

    settings_win: list[SettingsWindow | None] = [None]
    last_layer = [cfg.get("layer_mode", "desktop")]

    def sync_settings():
        if settings_win[0] is not None:
            settings_win[0].sync_from_cfg()

    def open_settings():
        if settings_win[0] is None:
            win = SettingsWindow(cfg, lambda: save_cfg(cfg))
            win.settings_changed.connect(on_settings_changed)
            win.items_changed.connect(on_items_changed)
            win.taskbar_changed.connect(lambda: apply_taskbar_style(cfg))
            win.reset_requested.connect(on_reset_defaults)
            win.open_config_requested.connect(lambda: (CFG_DIR.mkdir(parents=True, exist_ok=True), launch_target(CFG_DIR)))
            settings_win[0] = win
        else:
            settings_win[0].sync_from_cfg()
        settings_win[0].show()
        settings_win[0].raise_()
        settings_win[0].activateWindow()

    def on_settings_changed():
        cur_layer = cfg.get("layer_mode", "desktop")
        layer_changed = cur_layer != last_layer[0]
        last_layer[0] = cur_layer
        dock.apply_settings(layer_changed=layer_changed)

    def on_items_changed():
        dock.reload()

    def on_reset_defaults():
        keep_items = list(cfg.get("items", []))
        keep_scripts = list(cfg.get("startup_scripts", []))
        cfg.clear()
        cfg.update(DEFAULTS)
        cfg["items"] = keep_items
        cfg["startup_scripts"] = keep_scripts
        save_cfg(cfg)
        on_settings_changed()
        on_items_changed()
        apply_taskbar_style(cfg)
        if settings_win[0] is not None:
            settings_win[0].close()
            settings_win[0].deleteLater()
            settings_win[0] = None
            open_settings()

    _quitting = [False]

    def quit_app():
        if _quitting[0]:
            return
        _quitting[0] = True
        dock.win_sync_timer.stop()
        dock.tb_sync_timer.stop()
        dock.timer.stop()
        dock.theme_timer.stop()
        dock.tooltip.hide()
        dock.tooltip.close()
        if settings_win[0] is not None:
            settings_win[0].close()
        dock.hide()
        dock.close()
        tray.hide()
        server.close()
        restore_taskbar_default()
        QTimer.singleShot(250, app.quit)

    dock = Dock(cfg, open_settings, sync_settings, quit_app)
    dock.apply_visibility()
    QTimer.singleShot(100, dock._sync_windows_shell)

    app.aboutToQuit.connect(quit_app)

    server = QLocalServer(app)
    QLocalServer.removeServer(IPC_NAME)
    if server.listen(IPC_NAME):
        def _handle_ipc():
            conn = server.nextPendingConnection()
            if conn:
                conn.readyRead.connect(lambda: (open_settings(), conn.deleteLater()))
        server.newConnection.connect(_handle_ipc)

    tray = QSystemTrayIcon(get_app_icon(), app)
    menu = QMenu()

    def add_icon():
        f, _ = QFileDialog.getOpenFileName(None, "Add icon to dock")
        if f:
            dock.add_item(f)

    def add_script():
        f, _ = QFileDialog.getOpenFileName(
            None,
            "Choose a startup script",
            "",
            "Scripts (*.py *.bat *.cmd *.ps1 *.exe *.lnk);;All files (*)",
        )
        if f:
            cfg["startup_scripts"].append({"path": os.path.normpath(f), "enabled": True})
            save_cfg(cfg)
            sync_settings()

    def rebuild_scripts_menu():
        scripts_menu.clear()
        for s in cfg["startup_scripts"]:
            a = QAction(Path(s["path"]).name, scripts_menu, checkable=True)
            a.setChecked(s.get("enabled", True))
            a.toggled.connect(lambda on, s=s: (s.update(enabled=on), save_cfg(cfg), sync_settings()))
            scripts_menu.addAction(a)
        if cfg["startup_scripts"]:
            scripts_menu.addSeparator()
        rm = scripts_menu.addMenu("Remove")
        for s in list(cfg["startup_scripts"]):
            rm.addAction(
                Path(s["path"]).name,
                lambda s=s: (cfg["startup_scripts"].remove(s), save_cfg(cfg), rebuild_scripts_menu(), sync_settings()),
            )

    def sync_tray_checks():
        auto.blockSignals(True)
        auto.setChecked(autostart_enabled())
        auto.blockSignals(False)
        lock_act.blockSignals(True)
        lock_act.setChecked(bool(cfg.get("lock_position", False)))
        lock_act.blockSignals(False)
        dock_act.blockSignals(True)
        dock_act.setChecked(bool(cfg.get("dock_enabled", True)))
        dock_act.blockSignals(False)
        tb_act.blockSignals(True)
        tb_act.setChecked(bool(cfg.get("tb_enabled", True)))
        tb_act.blockSignals(False)

    act_settings = menu.addAction("Settings...")
    font = act_settings.font()
    font.setBold(True)
    act_settings.setFont(font)
    act_settings.triggered.connect(open_settings)

    menu.addAction("Add icon...", add_icon)
    scripts_menu = menu.addMenu("Startup scripts")
    scripts_menu.aboutToShow.connect(rebuild_scripts_menu)
    menu.addAction("Add startup script...", add_script)

    menu.addSeparator()
    dock_act = QAction("Enable Desktop Dock", menu, checkable=True)
    dock_act.toggled.connect(lambda on: (cfg.update(dock_enabled=on), save_cfg(cfg), dock.apply_visibility(), sync_settings()))
    menu.addAction(dock_act)

    tb_act = QAction("Transparent Windows Taskbar", menu, checkable=True)
    tb_act.toggled.connect(lambda on: (cfg.update(tb_enabled=on), save_cfg(cfg), apply_taskbar_style(cfg)))
    menu.addAction(tb_act)

    lock_act = QAction("Lock dock position", menu, checkable=True)
    lock_act.toggled.connect(lambda on: (cfg.update(lock_position=on), save_cfg(cfg), sync_settings()))
    menu.addAction(lock_act)

    auto = QAction("Run DeskAura with Windows", menu, checkable=True)
    auto.toggled.connect(lambda on: (set_autostart(on), sync_settings()))
    menu.addAction(auto)

    menu.aboutToShow.connect(sync_tray_checks)
    menu.addSeparator()
    menu.addAction("Quit", quit_app)

    tray.setContextMenu(menu)
    tray.setToolTip(APP_NAME)
    tray.activated.connect(
        lambda reason: open_settings() if reason == QSystemTrayIcon.DoubleClick else None
    )
    app._tray = tray
    app._tray_menu = menu
    tray.show()
    QTimer.singleShot(800, lambda: tray.show() if not tray.isVisible() else None)

    def run_startup_scripts():
        for s in cfg["startup_scripts"]:
            if s.get("enabled", True):
                launch_target(s["path"])

    QTimer.singleShot(3000, run_startup_scripts)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
