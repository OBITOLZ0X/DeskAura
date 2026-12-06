"""
DeskAura theme engine.

One source of truth for the dark/light palettes: the Qt stylesheet used by
the settings window and menus, the QPalette used by native dialogs, and the
colours painted directly by the dock (tooltip, glass backdrop, icons).

The active theme can follow Windows ("system"), or be forced to "dark" /
"light". Everything repaints live when the preference changes.
"""
from __future__ import annotations

import sys
from string import Template

from PySide6.QtGui import QColor, QGuiApplication, QPalette

try:  # pragma: no cover - only Windows has winreg
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

APP_VERSION = "2.1.0"

THEME_PREFS = ("system", "dark", "light")
THEME_LABELS = {"system": "System", "dark": "Dark", "light": "Light"}

# Colours are (red, green, blue, alpha).
_PALETTES: dict[str, dict[str, tuple[int, int, int, int]]] = {
    "dark": {
        # Surfaces
        "root_bg": (14, 17, 24, 255),
        "sidebar_bg": (19, 23, 34, 255),
        "card_bg": (22, 27, 38, 255),
        "inset_bg": (17, 21, 32, 255),
        "item_bg": (23, 29, 43, 255),
        "seg_bg": (29, 35, 50, 255),
        "seg_hover_bg": (37, 45, 64, 255),
        "ghost_bg": (30, 36, 51, 255),
        "ghost_hover_bg": (40, 48, 68, 255),
        # Text
        "root_fg": (229, 231, 235, 255),
        "title_fg": (249, 250, 251, 255),
        "muted_fg": (156, 163, 175, 255),
        "brand_fg": (249, 250, 251, 255),
        # Accent
        "accent": (37, 99, 235, 255),
        "accent_hover": (29, 78, 216, 255),
        "accent_fg": (96, 165, 250, 255),
        "accent_soft": (59, 130, 246, 46),
        "accent_border": (96, 165, 250, 153),
        "pill_bg": (59, 130, 246, 41),
        "pill_fg": (147, 197, 253, 255),
        "pill_border": (59, 130, 246, 77),
        # Lines & controls
        "border": (255, 255, 255, 18),
        "border_strong": (255, 255, 255, 26),
        "nav_hover": (255, 255, 255, 13),
        "nav_hover_fg": (243, 244, 246, 255),
        "switch_off": (42, 50, 68, 255),
        "slider_track": (38, 46, 66, 255),
        "slider_handle": (249, 250, 251, 255),
        "slider_handle_hover": (255, 255, 255, 255),
        "scrollbar": (255, 255, 255, 36),
        "scrollbar_hover": (255, 255, 255, 64),
        # Item list
        "item_border": (255, 255, 255, 13),
        "item_fg": (243, 244, 246, 255),
        "item_sel_bg": (37, 99, 235, 64),
        "item_sel_border": (96, 165, 250, 153),
        # Danger
        "danger_bg": (239, 68, 68, 38),
        "danger_fg": (252, 165, 165, 255),
        "danger_border": (239, 68, 68, 77),
        "danger_hover_bg": (239, 68, 68, 71),
        "danger_hover_fg": (255, 255, 255, 255),
        # Dock painting
        "tooltip_bg": (18, 22, 34, 232),
        "tooltip_border": (255, 255, 255, 42),
        "tooltip_fg": (248, 250, 252, 255),
        "glass_fill": (18, 22, 34, 255),
        "glass_border": (255, 255, 255, 42),
        "dock_hint_fg": (229, 231, 235, 210),
        "icon_tile_dark": (22, 26, 38, 225),
        "icon_tile_light": (248, 250, 252, 240),
        "icon_tile_frost": (255, 255, 255, 42),
    },
    "light": {
        # Surfaces
        "root_bg": (244, 246, 251, 255),
        "sidebar_bg": (255, 255, 255, 255),
        "card_bg": (255, 255, 255, 255),
        "inset_bg": (248, 250, 252, 255),
        "item_bg": (248, 250, 252, 255),
        "seg_bg": (238, 242, 249, 255),
        "seg_hover_bg": (226, 232, 242, 255),
        "ghost_bg": (241, 245, 249, 255),
        "ghost_hover_bg": (226, 232, 240, 255),
        # Text
        "root_fg": (51, 65, 85, 255),
        "title_fg": (15, 23, 42, 255),
        "muted_fg": (100, 116, 139, 255),
        "brand_fg": (15, 23, 42, 255),
        # Accent
        "accent": (37, 99, 235, 255),
        "accent_hover": (29, 78, 216, 255),
        "accent_fg": (37, 99, 235, 255),
        "accent_soft": (37, 99, 235, 26),
        "accent_border": (37, 99, 235, 64),
        "pill_bg": (37, 99, 235, 26),
        "pill_fg": (29, 78, 216, 255),
        "pill_border": (37, 99, 235, 56),
        # Lines & controls
        "border": (15, 23, 42, 20),
        "border_strong": (15, 23, 42, 31),
        "nav_hover": (15, 23, 42, 13),
        "nav_hover_fg": (15, 23, 42, 255),
        "switch_off": (203, 213, 225, 255),
        "slider_track": (226, 232, 240, 255),
        "slider_handle": (255, 255, 255, 255),
        "slider_handle_hover": (255, 255, 255, 255),
        "scrollbar": (15, 23, 42, 46),
        "scrollbar_hover": (15, 23, 42, 82),
        # Item list
        "item_border": (15, 23, 42, 15),
        "item_fg": (30, 41, 59, 255),
        "item_sel_bg": (37, 99, 235, 36),
        "item_sel_border": (37, 99, 235, 110),
        # Danger
        "danger_bg": (239, 68, 68, 26),
        "danger_fg": (220, 38, 38, 255),
        "danger_border": (239, 68, 68, 64),
        "danger_hover_bg": (239, 68, 68, 51),
        "danger_hover_fg": (153, 27, 27, 255),
        # Dock painting
        "tooltip_bg": (255, 255, 255, 240),
        "tooltip_border": (15, 23, 42, 26),
        "tooltip_fg": (15, 23, 42, 255),
        "glass_fill": (255, 255, 255, 255),
        "glass_border": (15, 23, 42, 26),
        "dock_hint_fg": (51, 65, 85, 220),
        "icon_tile_dark": (22, 26, 38, 225),
        "icon_tile_light": (255, 255, 255, 235),
        "icon_tile_frost": (255, 255, 255, 120),
    },
}

_active = "dark"


def system_theme() -> str:
    """Return the Windows app theme ("dark" or "light")."""
    if sys.platform == "win32" and winreg is not None:
        try:
            key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "AppsUseLightTheme")
            return "light" if int(value) else "dark"
        except Exception:
            pass
    app = QGuiApplication.instance()
    if app is not None:
        try:
            return "light" if app.palette().window().color().lightness() > 127 else "dark"
        except Exception:
            pass
    return "dark"


def resolve(pref: str | None) -> str:
    """Resolve a preference ("system" / "dark" / "light") to a real theme."""
    return pref if pref in ("dark", "light") else system_theme()


def set_active(pref: str | None) -> str:
    """Resolve and remember the active theme; returns the resolved name."""
    global _active
    _active = resolve(pref)
    return _active


def active() -> str:
    return _active


def is_dark() -> bool:
    return _active == "dark"


def color(key: str, alpha: int | None = None) -> QColor:
    """QColor for a palette role, optionally overriding the alpha channel."""
    r, g, b, a = _PALETTES[_active].get(key, (255, 0, 255, 255))
    if alpha is not None:
        a = max(0, min(255, int(alpha)))
    return QColor(r, g, b, a)


def rgba(key: str, alpha: int | None = None) -> str:
    """CSS rgba() string for a palette role."""
    c = color(key, alpha)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()})"


def mix(key_a: str, key_b: str, ratio: float) -> QColor:
    """Blend two palette roles (ratio 0.0 -> a, 1.0 -> b)."""
    a, b = color(key_a), color(key_b)
    t = max(0.0, min(1.0, ratio))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def ui_palette() -> QPalette:
    """QPalette for native dialogs, menus and tooltips."""
    pal = QPalette()
    pal.setColor(QPalette.Window, color("root_bg"))
    pal.setColor(QPalette.WindowText, color("root_fg"))
    pal.setColor(QPalette.Base, color("card_bg"))
    pal.setColor(QPalette.AlternateBase, color("inset_bg"))
    pal.setColor(QPalette.ToolTipBase, color("tooltip_bg"))
    pal.setColor(QPalette.ToolTipText, color("tooltip_fg"))
    pal.setColor(QPalette.Text, color("root_fg"))
    pal.setColor(QPalette.Button, color("ghost_bg"))
    pal.setColor(QPalette.ButtonText, color("root_fg"))
    pal.setColor(QPalette.BrightText, color("danger_fg"))
    pal.setColor(QPalette.Highlight, color("accent"))
    pal.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    pal.setColor(QPalette.PlaceholderText, color("muted_fg"))
    pal.setColor(QPalette.Link, color("accent_fg"))
    for group in (QPalette.Disabled,):
        pal.setColor(group, QPalette.Text, color("muted_fg"))
        pal.setColor(group, QPalette.WindowText, color("muted_fg"))
        pal.setColor(group, QPalette.ButtonText, color("muted_fg"))
    return pal


_SHEET = Template(
    """
QWidget#SettingsRoot {
    background-color: $root_bg;
    color: $root_fg;
    font-family: "Segoe UI", "Inter", "Segoe UI Variable Text", sans-serif;
    font-size: 13px;
}
QFrame#Sidebar {
    background-color: $sidebar_bg;
    border-right: 1px solid $border;
}
QLabel#BrandTitle {
    color: $brand_fg;
    font-size: 17px;
    font-weight: 700;
}
QLabel#BrandSub {
    color: $muted_fg;
    font-size: 11px;
}
QLabel#VersionTag {
    color: $muted_fg;
    font-size: 10px;
    letter-spacing: 1px;
}
QPushButton#NavBtn {
    text-align: left;
    padding: 10px 14px;
    border-radius: 10px;
    border: none;
    background: transparent;
    color: $muted_fg;
    font-weight: 500;
    font-size: 13px;
}
QPushButton#NavBtn:hover {
    background-color: $nav_hover;
    color: $nav_hover_fg;
}
QPushButton#NavBtn:checked {
    background-color: $accent_soft;
    color: $accent_fg;
    font-weight: 600;
}
QLabel#PageTitle {
    color: $title_fg;
    font-size: 20px;
    font-weight: 700;
}
QLabel#PageSubtitle {
    color: $muted_fg;
    font-size: 12px;
}
QFrame#Card {
    background-color: $card_bg;
    border: 1px solid $border;
    border-radius: 14px;
}
QLabel#CardTitle {
    color: $title_fg;
    font-size: 13px;
    font-weight: 600;
}
QLabel#CardDesc {
    color: $muted_fg;
    font-size: 11px;
}
QLabel#ValuePill {
    background-color: $pill_bg;
    color: $pill_fg;
    border: 1px solid $pill_border;
    border-radius: 8px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#SegBtn {
    background-color: $seg_bg;
    color: $root_fg;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 8px 10px;
    font-weight: 500;
}
QPushButton#SegBtn:hover {
    background-color: $seg_hover_bg;
    color: $title_fg;
}
QPushButton#SegBtn:checked {
    background-color: $accent;
    color: #FFFFFF;
    border: 1px solid $accent_border;
    font-weight: 600;
}
QPushButton#ActionBtn {
    background-color: $accent;
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton#ActionBtn:hover {
    background-color: $accent_hover;
}
QPushButton#GhostBtn {
    background-color: $ghost_bg;
    color: $root_fg;
    border: 1px solid $border_strong;
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 500;
}
QPushButton#GhostBtn:hover {
    background-color: $ghost_hover_bg;
}
QPushButton#DangerBtn {
    background-color: $danger_bg;
    color: $danger_fg;
    border: 1px solid $danger_border;
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 500;
}
QPushButton#DangerBtn:hover {
    background-color: $danger_hover_bg;
    color: $danger_hover_fg;
}
QSlider::groove:horizontal {
    height: 6px;
    background: $slider_track;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #6366F1);
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: $slider_handle;
    border: 2px solid $accent;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}
QSlider::handle:horizontal:hover {
    background: $slider_handle_hover;
    border-color: $accent_fg;
}
QListWidget#ItemList {
    background-color: $inset_bg;
    border: 1px solid $border;
    border-radius: 12px;
    padding: 6px;
    outline: none;
}
QListWidget#ItemList::item {
    background-color: $item_bg;
    border: 1px solid $item_border;
    border-radius: 10px;
    padding: 8px 10px;
    margin: 3px 0;
    color: $item_fg;
}
QListWidget#ItemList::item:selected {
    background-color: $item_sel_bg;
    border: 1px solid $item_sel_border;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QMessageBox, QDialog {
    background-color: $root_bg;
    color: $root_fg;
}
QLineEdit {
    background-color: $seg_bg;
    color: $root_fg;
    border: 1px solid $border_strong;
    border-radius: 8px;
    padding: 6px 10px;
}
QScrollBar:vertical {
    width: 8px;
    background: transparent;
}
QScrollBar::handle:vertical {
    background: $scrollbar;
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: $scrollbar_hover;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QMenu {
    background-color: $card_bg;
    color: $root_fg;
    border: 1px solid $border_strong;
    padding: 5px;
}
QMenu::item {
    padding: 7px 26px 7px 12px;
    border-radius: 7px;
}
QMenu::item:selected {
    background-color: $accent_soft;
    color: $accent_fg;
}
QMenu::item:disabled {
    color: $muted_fg;
}
QMenu::separator {
    height: 1px;
    background: $border;
    margin: 5px 8px;
}
QMenu::indicator {
    width: 14px;
    height: 14px;
    margin-left: 6px;
}
QToolTip {
    background-color: $tooltip_bg;
    color: $tooltip_fg;
    border: 1px solid $tooltip_border;
    border-radius: 6px;
    padding: 4px 7px;
}
"""
)


def stylesheet() -> str:
    """Full Qt stylesheet for the active theme."""
    keys = set(_PALETTES["dark"]) | set(_PALETTES["light"])
    values = {k: rgba(k) for k in keys}
    values["accent_soft"] = rgba("accent_soft")
    return _SHEET.substitute(values)


def apply_to_app(pref: str | None = None) -> str:
    """Apply the resolved theme to the running QApplication (palette + stylesheet)."""
    from PySide6.QtWidgets import QApplication

    name = set_active(pref) if pref is not None else _active
    app = QApplication.instance()
    if app is not None:
        app.setStyle("Fusion")
        app.setPalette(ui_palette())
        app.setStyleSheet(stylesheet())
    return name
