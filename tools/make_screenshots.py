"""Render the README screenshots without opening visible windows.

Usage:
    python tools/make_screenshots.py

Writes assets/preview-dark.png, assets/preview-light.png,
assets/settings-dark.png and assets/settings-light.png.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QRadialGradient  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import theme  # noqa: E402
from deskaura import DEFAULTS  # noqa: E402

ASSET_DIR = ROOT / "assets"
ASSET_DIR.mkdir(exist_ok=True)

DEMO_APPS = [
    ("Notepad", r"C:\Windows\System32\notepad.exe"),
    ("Paint", r"C:\Windows\System32\mspaint.exe"),
    ("Explorer", r"C:\Windows\explorer.exe"),
    ("Terminal", r"C:\Windows\System32\cmd.exe"),
    ("Task Manager", r"C:\Windows\System32\Taskmgr.exe"),
    ("Snipping Tool", r"C:\Windows\System32\SnippingTool.exe"),
    ("Settings", r"C:\Windows\ImmersiveControlPanel\SystemSettings.exe"),
]


def demo_cfg(theme_pref: str) -> dict:
    cfg = dict(DEFAULTS)
    cfg.update(
        {
            "theme": theme_pref,
            "bg_style": "auto",
            "bg_opacity": 62,
            "icon_size": 54,
            "gap": 14,
            "corner_radius": 24,
            "icon_roundness": 26,
            "show_tooltips": True,
            "position": "bottom",
            "layer_mode": "desktop",
        }
    )
    cfg["items"] = [
        {"name": name, "path": path}
        for name, path in DEMO_APPS
        if Path(path).exists()
    ]
    return cfg


def paint_wallpaper(width: int, height: int, dark: bool) -> QImage:
    img = QImage(width, height, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    grad = QLinearGradient(0, 0, width, height)
    if dark:
        grad.setColorAt(0.0, QColor("#080D1A"))
        grad.setColorAt(0.55, QColor("#111A30"))
        grad.setColorAt(1.0, QColor("#221838"))
        blobs = [
            (width * 0.16, height * 0.22, height * 0.95, QColor(14, 165, 233, 90)),
            (width * 0.82, height * 0.85, height * 0.85, QColor(147, 51, 234, 80)),
            (width * 0.55, height * 0.05, height * 0.6, QColor(56, 189, 248, 44)),
        ]
    else:
        grad.setColorAt(0.0, QColor("#EAF2FF"))
        grad.setColorAt(0.55, QColor("#F6F9FF"))
        grad.setColorAt(1.0, QColor("#F6EEFF"))
        blobs = [
            (width * 0.16, height * 0.22, height * 0.95, QColor(56, 189, 248, 70)),
            (width * 0.82, height * 0.85, height * 0.85, QColor(168, 85, 247, 52)),
            (width * 0.55, height * 0.05, height * 0.6, QColor(99, 102, 241, 34)),
        ]
    p.fillRect(0, 0, width, height, grad)
    p.setPen(Qt.NoPen)
    for cx, cy, radius, col in blobs:
        rg = QRadialGradient(QPointF(cx, cy), radius)
        rg.setColorAt(0.0, col)
        rg.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
        p.setBrush(rg)
        p.drawEllipse(QPointF(cx, cy), radius, radius)
    p.end()
    return img


def render_dock(theme_pref: str) -> QImage:
    from deskaura import Dock

    cfg = demo_cfg(theme_pref)
    theme.apply_to_app(theme_pref)
    dock = Dock(cfg, lambda: None, lambda: None, lambda: None)
    dock.show()
    QApplication.processEvents()
    pm = dock.grab()
    dock.hide()

    canvas_w = 1200
    canvas_h = 300
    base = paint_wallpaper(canvas_w, canvas_h, theme_pref == "dark")
    p = QPainter(base)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    x = (canvas_w - pm.width()) // 2
    y = canvas_h - pm.height() - 54
    p.drawPixmap(x, y, pm)
    p.end()
    return base


def render_settings(theme_pref: str) -> QImage:
    from settings_ui import SettingsWindow

    cfg = demo_cfg(theme_pref)
    theme.apply_to_app(theme_pref)
    win = SettingsWindow(cfg, lambda: None)
    win.resize(900, 660)
    win.show()
    win.nav_grp.button(1).click()
    QApplication.processEvents()
    QApplication.processEvents()
    pm = win.grab()
    win.hide()
    return pm.toImage()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("DeskAura")
    theme.apply_to_app("dark")

    for pref, label in (("dark", "dark"), ("light", "light")):
        render_dock(pref).save(str(ASSET_DIR / f"preview-{label}.png"))
        print("wrote assets/preview-%s.png" % label)
        render_settings(pref).save(str(ASSET_DIR / f"settings-{label}.png"))
        print("wrote assets/settings-%s.png" % label)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
