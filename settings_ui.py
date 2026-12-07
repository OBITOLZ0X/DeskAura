"""
Modern visual Settings UI for DeskAura (Desktop Dock & Taskbar Studio).
Uses sliders, animated toggle switches, option cards, color swatches, and visual lists.
"""
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt,
                            Property, Signal)
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSlider,
    QStackedWidget, QVBoxLayout, QWidget,
)

from theme import (
    APP_VERSION, THEME_LABELS, THEME_PREFS, apply_to_app, color as theme_color,
    is_dark,
)
from win_helpers import (
    apply_titlebar_theme, apply_window_icon, autostart_enabled, extract_item_icon,
    get_app_icon, launch_target, set_autostart,
)


def shape_icon_pixmap(pm: QPixmap, roundness_pct: int = 26, tile_style: str = "none", size: int = 128) -> QPixmap:
    """Render an icon with smooth rounded squircle corners and optional backing tile."""
    if pm.isNull():
        return pm
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)

    rad = size * (max(0, min(50, roundness_pct)) / 100.0)
    rect = QRectF(0, 0, size, size)
    clip = QPainterPath()
    clip.addRoundedRect(rect, rad, rad)
    p.setClipPath(clip)

    if tile_style == "dark":
        p.fillRect(rect, QColor(22, 26, 38, 225))
    elif tile_style == "light":
        p.fillRect(rect, QColor(248, 250, 252, 240))
    elif tile_style == "frost":
        p.fillRect(rect, QColor(255, 255, 255, 42))

    pad = size * 0.12 if tile_style != "none" else 0.0
    target = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
    p.drawPixmap(target, pm, QRectF(pm.rect()))
    p.end()
    return out


class ToggleSwitch(QPushButton):
    """Animated modern pill toggle switch."""

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def getThumbPos(self) -> float:
        return self._pos

    def setThumbPos(self, val: float):
        self._pos = val
        self.update()

    thumbPos = Property(float, getThumbPos, setThumbPos)

    def _animate(self, checked: bool):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        bg = theme_color("accent") if self.isChecked() else theme_color("switch_off")
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        pad = 3.0
        d = h - 2 * pad
        x = pad + self._pos * (w - d - 2 * pad)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, pad, d, d))


def make_card(title: str = "", subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(10)
    if title:
        t = QLabel(title)
        t.setObjectName("CardTitle")
        lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("CardDesc")
        s.setWordWrap(True)
        lay.addWidget(s)
    return card, lay


def make_toggle_row(title: str, desc: str, checked: bool, on_change) -> tuple[QWidget, ToggleSwitch]:
    row = QWidget()
    hl = QHBoxLayout(row)
    hl.setContentsMargins(0, 2, 0, 2)
    hl.setSpacing(12)
    txt = QVBoxLayout()
    txt.setSpacing(2)
    lbl = QLabel(title)
    lbl.setObjectName("CardTitle")
    sub = QLabel(desc)
    sub.setObjectName("CardDesc")
    sub.setWordWrap(True)
    txt.addWidget(lbl)
    txt.addWidget(sub)
    sw = ToggleSwitch(checked)
    sw.toggled.connect(on_change)
    hl.addLayout(txt, 1)
    hl.addWidget(sw, 0, Qt.AlignVCenter)
    return row, sw


def make_slider_row(
    title: str,
    desc: str,
    minimum: int,
    maximum: int,
    value: int,
    formatter,
    on_change,
) -> tuple[QWidget, QSlider, QLabel]:
    box = QWidget()
    vl = QVBoxLayout(box)
    vl.setContentsMargins(0, 2, 0, 2)
    vl.setSpacing(6)

    top = QHBoxLayout()
    txt = QVBoxLayout()
    txt.setSpacing(1)
    lbl = QLabel(title)
    lbl.setObjectName("CardTitle")
    sub = QLabel(desc)
    sub.setObjectName("CardDesc")
    sub.setWordWrap(True)
    txt.addWidget(lbl)
    txt.addWidget(sub)

    pill = QLabel(formatter(value))
    pill.setObjectName("ValuePill")
    pill.setAlignment(Qt.AlignCenter)
    pill.setMinimumWidth(62)

    top.addLayout(txt, 1)
    top.addWidget(pill, 0, Qt.AlignVCenter)

    slider = QSlider(Qt.Horizontal)
    slider.setRange(minimum, maximum)
    slider.setValue(max(minimum, min(maximum, value)))
    slider.setCursor(Qt.PointingHandCursor)

    def _updated(val: int):
        pill.setText(formatter(val))
        on_change(val)

    slider.valueChanged.connect(_updated)
    vl.addLayout(top)
    vl.addWidget(slider)
    return box, slider, pill


def make_segmented_options(
    options: list[tuple[str, str]],
    current: str,
    on_select,
    columns: int | None = None,
) -> tuple[QWidget, dict[str, QPushButton]]:
    """Exclusive buttons laid out in a grid so long option lists still fit narrow windows."""
    wrap = QWidget()
    cols = columns or (2 if len(options) > 3 else max(1, len(options)))
    gl = QGridLayout(wrap)
    gl.setContentsMargins(0, 0, 0, 0)
    gl.setHorizontalSpacing(8)
    gl.setVerticalSpacing(6)
    grp = QButtonGroup(wrap)
    grp.setExclusive(True)
    buttons: dict[str, QPushButton] = {}
    for idx, (key, label) in enumerate(options):
        btn = QPushButton(label)
        btn.setObjectName("SegBtn")
        btn.setCheckable(True)
        btn.setChecked(key == current)
        btn.setCursor(Qt.PointingHandCursor)
        grp.addButton(btn)
        gl.addWidget(btn, idx // cols, idx % cols)
        buttons[key] = btn
        btn.clicked.connect(lambda _=False, k=key: on_select(k))
    for col in range(cols):
        gl.setColumnStretch(col, 1)
    return wrap, buttons


class SettingsWindow(QWidget):
    """Modern tabbed settings panel for DeskAura with instant live updates."""

    settings_changed = Signal()
    items_changed = Signal()
    taskbar_changed = Signal()
    reset_requested = Signal()
    open_config_requested = Signal()

    def __init__(self, cfg: dict, on_save, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.on_save = on_save
        self.setObjectName("SettingsRoot")
        self.setWindowTitle("DeskAura Settings")
        self.setWindowIcon(get_app_icon())
        self.resize(900, 660)
        self.setMinimumSize(820, 560)
        apply_to_app(self.cfg.get("theme", "system"))

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Sidebar ----
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(218)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(16, 20, 16, 16)
        sb_lay.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(get_app_icon().pixmap(38, 38))
        brand_txt = QVBoxLayout()
        brand_txt.setSpacing(0)
        t = QLabel("DeskAura")
        t.setObjectName("BrandTitle")
        s = QLabel("Dock & Taskbar Studio")
        s.setObjectName("BrandSub")
        brand_txt.addWidget(t)
        brand_txt.addWidget(s)
        brand.addWidget(icon_lbl)
        brand.addLayout(brand_txt, 1)
        sb_lay.addLayout(brand)
        sb_lay.addSpacing(14)

        self.nav_grp = QButtonGroup(self)
        self.nav_grp.setExclusive(True)
        self.stack = QStackedWidget()

        nav_items = [
            ("Position & Layer", self._build_position_page()),
            ("Icons & Appearance", self._build_appearance_page()),
            ("Windows Taskbar", self._build_taskbar_page()),
            ("Dock Apps", self._build_apps_page()),
            ("Startup & System", self._build_system_page()),
        ]
        for idx, (label, page) in enumerate(nav_items):
            btn = QPushButton(label)
            btn.setObjectName("NavBtn")
            btn.setCheckable(True)
            btn.setChecked(idx == 0)
            btn.setCursor(Qt.PointingHandCursor)
            self.nav_grp.addButton(btn, idx)
            sb_lay.addWidget(btn)
            self.stack.addWidget(self._wrap_scroll(page))

        self.nav_grp.idClicked.connect(self.stack.setCurrentIndex)
        sb_lay.addStretch(1)

        hint = QLabel("Drag dock directly when\n'Lock Position' is off.")
        hint.setObjectName("BrandSub")
        sb_lay.addWidget(hint)
        ver = QLabel(f"v{APP_VERSION}  ·  MIT License")
        ver.setObjectName("VersionTag")
        sb_lay.addWidget(ver)

        root.addWidget(sidebar)
        root.addWidget(self.stack, 1)

    def showEvent(self, event):
        super().showEvent(event)
        apply_window_icon(int(self.winId()))
        apply_titlebar_theme(int(self.winId()), is_dark())

    def _wrap_scroll(self, content: QWidget) -> QScrollArea:
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setWidget(content)
        return sc

    def _commit(self, reload_items: bool = False, taskbar: bool = False):
        self.on_save()
        if reload_items:
            self.items_changed.emit()
        if taskbar:
            self.taskbar_changed.emit()
        if not reload_items and not taskbar:
            self.settings_changed.emit()

    def _page_shell(self, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(14)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        s = QLabel(subtitle)
        s.setObjectName("PageSubtitle")
        s.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(s)
        return w, lay

    # ---------- Tab 1: Position & Layer ----------
    def _build_position_page(self) -> QWidget:
        page, lay = self._page_shell(
            "Position & Layer",
            "Control where the dock floats and keep it visible on the desktop even on Show Desktop.",
        )

        c_vis, l_vis = make_card("Desktop Dock", "Enable or disable the floating dock, or hide its empty placeholder.")
        r_dock_on, self._dock_en_sw = make_toggle_row(
            "Enable Desktop Dock",
            "Show the floating app dock on your desktop. Turn off to use DeskAura for Taskbar transparency only.",
            bool(self.cfg.get("dock_enabled", True)),
            lambda v: self._set_cfg("dock_enabled", v),
        )
        r_empty_on, self._empty_sw = make_toggle_row(
            "Show Empty Placeholder",
            "Show 'DeskAura • Drop apps here' pill when no apps are added to the dock.",
            bool(self.cfg.get("show_empty_hint", True)),
            lambda v: self._set_cfg("show_empty_hint", v),
        )
        l_vis.addWidget(r_dock_on)
        l_vis.addWidget(r_empty_on)
        lay.addWidget(c_vis)

        c_layer, l_layer = make_card(
            "Window Layer",
            "Desktop Only keeps the dock on the desktop (survives Show Desktop / Win+D) below open apps.",
        )
        layer_opts = [
            ("desktop", "Desktop Only"),
            ("top", "Always on Top"),
            ("autohide", "Auto-Hide"),
        ]
        seg_layer, self._layer_btns = make_segmented_options(
            layer_opts, self.cfg.get("layer_mode", "desktop"), lambda m: self._set_cfg("layer_mode", m)
        )
        l_layer.addWidget(seg_layer)
        lay.addWidget(c_layer)

        c_pos, l_pos = make_card(
            "Screen Placement",
            "Snap the dock to any screen edge, or choose Free Floating to place it anywhere.",
        )
        pos_opts = [
            ("bottom", "Bottom"),
            ("top", "Top"),
            ("left", "Left"),
            ("right", "Right"),
            ("free", "Free"),
        ]
        seg_pos, self._pos_btns = make_segmented_options(
            pos_opts, self.cfg.get("position", "bottom"), self._set_position
        )
        l_pos.addWidget(seg_pos)

        screens = QApplication.screens()
        if len(screens) > 1:
            scr_opts = [(str(i), f"Display {i + 1}") for i in range(len(screens))]
            seg_scr, _ = make_segmented_options(
                scr_opts, str(self.cfg.get("screen_index", 0)), lambda k: self._set_cfg("screen_index", int(k))
            )
            l_pos.addWidget(seg_scr)

        row_lock, self._lock_sw = make_toggle_row(
            "Lock Dock Position",
            "Turn off to drag the dock freely anywhere on your desktop with the mouse.",
            bool(self.cfg.get("lock_position", False)),
            lambda v: self._set_cfg("lock_position", v),
        )
        l_pos.addWidget(row_lock)
        lay.addWidget(c_pos)

        c_fine, l_fine = make_card("Fine Positioning", "Adjust screen edge distance and position along the edge.")
        r_margin, _, _ = make_slider_row(
            "Edge Distance",
            "Gap between the dock and the screen edge.",
            0, 120, int(self.cfg.get("edge_margin", 18)),
            lambda v: f"{v} px",
            lambda v: self._set_cfg("edge_margin", v),
        )
        r_align, _, _ = make_slider_row(
            "Edge Slide Offset",
            "Slide the dock left/right (or up/down) along the chosen edge.",
            0, 100, int(self.cfg.get("edge_align", 50)),
            lambda v: "Center" if 48 <= v <= 52 else f"{v}%",
            lambda v: self._set_cfg("edge_align", v),
        )
        l_fine.addWidget(r_margin)
        l_fine.addWidget(r_align)
        lay.addWidget(c_fine)

        lay.addStretch(1)
        return page

    def _set_position(self, pos: str):
        self.cfg["position"] = pos
        if pos == "free" and not self.cfg.get("free_pos"):
            scr = QApplication.primaryScreen().availableGeometry()
            self.cfg["free_pos"] = [scr.x() + scr.width() // 2, scr.y() + scr.height() - 90]
        self._commit()

    def _set_cfg(self, key: str, value, reload_items: bool = False):
        self.cfg[key] = value
        self._commit(reload_items=reload_items)
        if reload_items:
            self.refresh_apps_list()

    def _set_theme(self, pref: str):
        self.cfg["theme"] = pref
        apply_to_app(pref)
        apply_titlebar_theme(int(self.winId()), is_dark())
        self._commit()

    # ---------- Tab 2: Icons & Appearance ----------
    def _build_appearance_page(self) -> QWidget:
        page, lay = self._page_shell(
            "Icons & Appearance",
            "Pick a dark or light studio, then shape icons with rounded corners, hover zoom and modern labels.",
        )

        c_theme, l_theme = make_card(
            "Appearance Mode",
            "System follows your Windows app theme and switches automatically when Windows does.",
        )
        theme_opts = [(key, THEME_LABELS[key]) for key in THEME_PREFS]
        seg_theme, self._theme_btns = make_segmented_options(
            theme_opts, self.cfg.get("theme", "system"), self._set_theme
        )
        l_theme.addWidget(seg_theme)
        lay.addWidget(c_theme)

        c_shape, l_shape = make_card(
            "Unified Icon Shape",
            "Automatically rounds sharp square icons so every icon matches a modern style.",
        )
        r_round, _, _ = make_slider_row(
            "Icon Corner Roundness",
            "0% = sharp square, 26% = modern squircle, 50% = circle.",
            0, 50, int(self.cfg.get("icon_roundness", 26)),
            lambda v: f"{v}%",
            lambda v: self._set_cfg("icon_roundness", v, reload_items=True),
        )
        tile_opts = [
            ("none", "No Tile"),
            ("dark", "Dark Tile"),
            ("light", "Light Tile"),
            ("frost", "Frost Tile"),
        ]
        seg_tile, _ = make_segmented_options(
            tile_opts,
            self.cfg.get("icon_tile", "none"),
            lambda k: self._set_cfg("icon_tile", k, reload_items=True),
        )
        l_shape.addWidget(r_round)
        l_shape.addWidget(seg_tile)
        lay.addWidget(c_shape)

        c_size, l_size = make_card("Icons & Hover Zoom", "Adjust base size and hover magnification.")
        r_icon, _, _ = make_slider_row(
            "Icon Size",
            "Base size of every icon on the dock.",
            28, 96, int(self.cfg.get("icon_size", 48)),
            lambda v: f"{v} px",
            lambda v: self._set_cfg("icon_size", v),
        )
        r_zoom_on, _ = make_toggle_row(
            "Hover Magnification",
            "Smoothly enlarge icons when moving the cursor across the dock.",
            bool(self.cfg.get("hover_zoom_enabled", True)),
            lambda v: self._set_cfg("hover_zoom_enabled", v),
        )
        r_zoom, _, _ = make_slider_row(
            "Zoom Strength",
            "Keep around 1.20x–1.35x for subtle zoom without oversized icons.",
            100, 180, int(round(float(self.cfg.get("max_scale", 1.25)) * 100)),
            lambda v: f"{v / 100:.2f}x",
            lambda v: self._set_cfg("max_scale", round(v / 100.0, 2)),
        )
        r_gap, _, _ = make_slider_row(
            "Icon Spacing",
            "Space between adjacent icons.",
            2, 32, int(self.cfg.get("gap", 12)),
            lambda v: f"{v} px",
            lambda v: self._set_cfg("gap", v),
        )
        l_size.addWidget(r_icon)
        l_size.addWidget(r_zoom_on)
        l_size.addWidget(r_zoom)
        l_size.addWidget(r_gap)
        lay.addWidget(c_size)

        c_bg, l_bg = make_card("Dock Background", "Match Theme follows the selected light/dark appearance.")
        bg_opts = [
            ("auto", "Match Theme"),
            ("none", "No Background"),
            ("dark_glass", "Dark Glass"),
            ("light_glass", "Light Glass"),
            ("midnight", "Midnight Pill"),
        ]
        seg_bg, _ = make_segmented_options(
            bg_opts, self.cfg.get("bg_style", "none"), lambda k: self._set_cfg("bg_style", k)
        )
        r_op, _, _ = make_slider_row(
            "Background Opacity",
            "Controls glass tint visibility when a background style is active.",
            10, 95, int(self.cfg.get("bg_opacity", 55)),
            lambda v: f"{v}%",
            lambda v: self._set_cfg("bg_opacity", v),
        )
        r_rad, _, _ = make_slider_row(
            "Dock Corner Roundness",
            "Adjust pill curvature for the dock backdrop.",
            6, 36, int(self.cfg.get("corner_radius", 20)),
            lambda v: f"{v} px",
            lambda v: self._set_cfg("corner_radius", v),
        )
        l_bg.addWidget(seg_bg)
        l_bg.addWidget(r_op)
        l_bg.addWidget(r_rad)
        lay.addWidget(c_bg)

        c_tip, l_tip = make_card("Hover App Name Label", "Customize the floating app name shown when hovering dock icons.")
        r_tip, _ = make_toggle_row(
            "Show App Name on Hover",
            "Display or hide the floating label above/below the hovered icon.",
            bool(self.cfg.get("show_tooltips", True)),
            lambda v: self._set_cfg("show_tooltips", v),
        )
        tip_shape_opts = [
            ("pill", "Pill"),
            ("rounded", "Soft Box"),
            ("sharp", "Sharp"),
        ]
        seg_tshape, _ = make_segmented_options(
            tip_shape_opts, self.cfg.get("tooltip_shape", "pill"), lambda k: self._set_cfg("tooltip_shape", k)
        )
        tip_bg_opts = [
            ("auto", "Auto"),
            ("dark", "Dark"),
            ("light", "Light"),
            ("accent", "Accent"),
            ("none", "Text Only"),
        ]
        seg_tbg, _ = make_segmented_options(
            tip_bg_opts, self.cfg.get("tooltip_bg", "auto"), lambda k: self._set_cfg("tooltip_bg", k)
        )
        r_top, _, _ = make_slider_row(
            "Label Background Opacity",
            "Adjust transparency of the hover label background.",
            20, 100, int(self.cfg.get("tooltip_opacity", 90)),
            lambda v: f"{v}%",
            lambda v: self._set_cfg("tooltip_opacity", v),
        )
        l_tip.addWidget(r_tip)
        l_tip.addWidget(seg_tshape)
        l_tip.addWidget(seg_tbg)
        l_tip.addWidget(r_top)
        lay.addWidget(c_tip)

        lay.addStretch(1)
        return page

    # ---------- Tab 3: Windows Taskbar ----------
    def _build_taskbar_page(self) -> QWidget:
        page, lay = self._page_shell(
            "Windows Taskbar",
            "Built-in TranslucentTB-style engine to make your Windows taskbar transparent, blurred, or acrylic.",
        )

        c_tb, l_tb = make_card("Taskbar Appearance")
        r_on, _ = make_toggle_row(
            "Customize Windows Taskbar",
            "Automatically applies transparent/custom taskbar styling whenever DeskAura runs.",
            bool(self.cfg.get("tb_enabled", True)),
            lambda v: self._set_tb("tb_enabled", v),
        )
        tb_modes = [
            ("clear", "Clear (Transparent)"),
            ("acrylic", "Acrylic"),
            ("blur", "Blur"),
            ("opaque", "Opaque Tint"),
        ]
        seg_mode, _ = make_segmented_options(
            tb_modes, self.cfg.get("tb_mode", "clear"), lambda k: self._set_tb("tb_mode", k)
        )
        r_op, _, _ = make_slider_row(
            "Taskbar Tint Opacity",
            "0% = 100% pure clear glass. Increase for dark smoke or tinted glass.",
            0, 95, int(self.cfg.get("tb_opacity", 0)),
            lambda v: f"{v}%",
            lambda v: self._set_tb("tb_opacity", v),
        )

        color_opts = [
            ("#000000", "Pure Clear"),
            ("#0B1020", "Midnight"),
            ("#1E293B", "Slate"),
            ("#0F172A", "Ocean"),
            ("#F8FAFC", "Frost White"),
        ]
        seg_col, _ = make_segmented_options(
            color_opts, self.cfg.get("tb_color", "#000000"), lambda k: self._set_tb("tb_color", k)
        )

        l_tb.addWidget(r_on)
        l_tb.addWidget(seg_mode)
        l_tb.addWidget(r_op)
        l_tb.addWidget(seg_col)
        lay.addWidget(c_tb)

        c_dyn, l_dyn = make_card(
            "Dynamic Behavior",
            "Automatically change taskbar style when any window is maximized.",
        )
        r_dyn, _ = make_toggle_row(
            "Switch Style on Maximized Window",
            "Keep taskbar clear on the desktop, and apply blur/acrylic when an app is maximized.",
            bool(self.cfg.get("tb_dynamic_max", False)),
            lambda v: self._set_tb("tb_dynamic_max", v),
        )
        max_modes = [
            ("acrylic", "Acrylic"),
            ("blur", "Blur"),
            ("opaque", "Opaque"),
            ("clear", "Stay Clear"),
        ]
        seg_max, _ = make_segmented_options(
            max_modes, self.cfg.get("tb_max_mode", "acrylic"), lambda k: self._set_tb("tb_max_mode", k)
        )
        l_dyn.addWidget(r_dyn)
        l_dyn.addWidget(seg_max)
        lay.addWidget(c_dyn)

        lay.addStretch(1)
        return page

    def _set_tb(self, key: str, value):
        self.cfg[key] = value
        self._commit(taskbar=True)

    # ---------- Tab 4: Dock Apps ----------
    def _build_apps_page(self) -> QWidget:
        page, lay = self._page_shell(
            "Dock Apps & Shortcuts",
            "Add apps, games, folders, or shortcuts. Reorder or customize icons below.",
        )

        self.apps_list = QListWidget()
        self.apps_list.setObjectName("ItemList")
        self.apps_list.setIconSize(QSize(34, 34))
        self.apps_list.setSelectionMode(QAbstractItemView.SingleSelection)
        lay.addWidget(self.apps_list, 1)

        row1 = QGridLayout()
        row1.setHorizontalSpacing(8)
        row1.setVerticalSpacing(8)
        b_add = QPushButton("+ Add App / File")
        b_add.setObjectName("ActionBtn")
        b_add.clicked.connect(self._add_app_file)

        b_dir = QPushButton("+ Add Folder")
        b_dir.setObjectName("GhostBtn")
        b_dir.clicked.connect(self._add_folder)

        b_ico = QPushButton("Custom Icon")
        b_ico.setObjectName("GhostBtn")
        b_ico.clicked.connect(self._change_item_icon)

        b_ren = QPushButton("Rename")
        b_ren.setObjectName("GhostBtn")
        b_ren.clicked.connect(self._rename_item)

        b_up = QPushButton("Move Up")
        b_up.setObjectName("GhostBtn")
        b_up.clicked.connect(lambda: self._move_item(-1))

        b_dn = QPushButton("Move Down")
        b_dn.setObjectName("GhostBtn")
        b_dn.clicked.connect(lambda: self._move_item(1))

        b_rm = QPushButton("Remove")
        b_rm.setObjectName("DangerBtn")
        b_rm.clicked.connect(self._remove_item)

        row1.addWidget(b_add, 0, 0)
        row1.addWidget(b_dir, 0, 1)
        row1.addWidget(b_ico, 1, 0)
        row1.addWidget(b_ren, 1, 1)
        row1.addWidget(b_up, 2, 0)
        row1.addWidget(b_dn, 2, 1)
        row1.addWidget(b_rm, 3, 0, 1, 2)
        row1.setColumnStretch(0, 1)
        row1.setColumnStretch(1, 1)

        lay.addLayout(row1)
        self.refresh_apps_list()
        return page

    def refresh_apps_list(self):
        if not hasattr(self, "apps_list"):
            return
        cur = self.apps_list.currentRow()
        self.apps_list.clear()
        rnd = int(self.cfg.get("icon_roundness", 26))
        tile = self.cfg.get("icon_tile", "none")
        for it in self.cfg.get("items", []):
            raw_pm = extract_item_icon(it.get("path", ""), it.get("icon", ""), it.get("name", ""))
            pm = shape_icon_pixmap(raw_pm, rnd, tile, 68)
            lw = QListWidgetItem(QIcon(pm), f"{it.get('name', 'Item')}   —   {it.get('path', '')}")
            self.apps_list.addItem(lw)
        if 0 <= cur < self.apps_list.count():
            self.apps_list.setCurrentRow(cur)

    def _add_app_file(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add Apps, Shortcuts, or Files to Dock")
        if not files:
            return
        for f in files:
            p = str(Path(f))
            self.cfg["items"].append({"name": Path(p).stem or p, "path": p})
        self._commit(reload_items=True)
        self.refresh_apps_list()

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Add Folder to Dock")
        if not d:
            return
        p = str(Path(d))
        self.cfg["items"].append({"name": Path(p).name or p, "path": p})
        self._commit(reload_items=True)
        self.refresh_apps_list()

    def _change_item_icon(self):
        idx = self.apps_list.currentRow()
        if idx < 0:
            return
        f, _ = QFileDialog.getOpenFileName(
            self, "Choose Custom Icon", "", "Icons & Images (*.ico *.png *.jpg *.jpeg *.svg *.bmp)"
        )
        if not f:
            return
        self.cfg["items"][idx]["icon"] = str(Path(f))
        self._commit(reload_items=True)
        self.refresh_apps_list()

    def _rename_item(self):
        idx = self.apps_list.currentRow()
        if idx < 0:
            return
        cur_name = self.cfg["items"][idx].get("name", "")
        name, ok = QInputDialog.getText(self, "Rename Dock Item", "Display name:", text=cur_name)
        if ok and name.strip():
            self.cfg["items"][idx]["name"] = name.strip()
            self._commit(reload_items=True)
            self.refresh_apps_list()

    def _move_item(self, delta: int):
        idx = self.apps_list.currentRow()
        items = self.cfg.get("items", [])
        new_idx = idx + delta
        if idx < 0 or not (0 <= new_idx < len(items)):
            return
        items[idx], items[new_idx] = items[new_idx], items[idx]
        self._commit(reload_items=True)
        self.refresh_apps_list()
        self.apps_list.setCurrentRow(new_idx)

    def _remove_item(self):
        idx = self.apps_list.currentRow()
        if idx < 0:
            return
        del self.cfg["items"][idx]
        self._commit(reload_items=True)
        self.refresh_apps_list()

    # ---------- Tab 5: Startup & System ----------
    def _build_system_page(self) -> QWidget:
        page, lay = self._page_shell(
            "Startup & System",
            "Configure Windows boot startup (Task Manager Startup apps) and background scripts.",
        )

        c_boot, l_boot = make_card("Windows Startup", "Registered as 'DeskAura' in Task Manager -> Startup apps.")
        r_auto, self._auto_sw = make_toggle_row(
            "Run DeskAura when Windows starts",
            "Starts silently with zero console window. You can also Enable/Disable DeskAura from Task Manager.",
            autostart_enabled(),
            set_autostart,
        )
        l_boot.addWidget(r_auto)
        lay.addWidget(c_boot)

        c_scr, l_scr = make_card(
            "Startup Scripts",
            "Optional scripts or apps launched silently 3 seconds after DeskAura starts.",
        )
        self.scripts_list = QListWidget()
        self.scripts_list.setObjectName("ItemList")
        self.scripts_list.setMaximumHeight(165)
        l_scr.addWidget(self.scripts_list)

        s_btns = QGridLayout()
        s_btns.setHorizontalSpacing(8)
        s_btns.setVerticalSpacing(8)
        b_sadd = QPushButton("+ Add Script")
        b_sadd.setObjectName("ActionBtn")
        b_sadd.clicked.connect(self._add_startup_script)

        b_stog = QPushButton("Enable / Disable")
        b_stog.setObjectName("GhostBtn")
        b_stog.clicked.connect(self._toggle_startup_script)

        b_srun = QPushButton("Run Now")
        b_srun.setObjectName("GhostBtn")
        b_srun.clicked.connect(self._run_startup_script)

        b_srm = QPushButton("Remove")
        b_srm.setObjectName("DangerBtn")
        b_srm.clicked.connect(self._remove_startup_script)

        s_btns.addWidget(b_sadd, 0, 0)
        s_btns.addWidget(b_srun, 0, 1)
        s_btns.addWidget(b_stog, 1, 0)
        s_btns.addWidget(b_srm, 1, 1)
        s_btns.setColumnStretch(0, 1)
        s_btns.setColumnStretch(1, 1)
        l_scr.addLayout(s_btns)
        lay.addWidget(c_scr)

        c_util, l_util = make_card("Maintenance")
        u_row = QVBoxLayout()
        u_row.setSpacing(8)
        b_cfg = QPushButton("Open Config Folder")
        b_cfg.setObjectName("GhostBtn")
        b_cfg.clicked.connect(self.open_config_requested.emit)

        b_rst = QPushButton("Reset Settings to Default")
        b_rst.setObjectName("DangerBtn")
        b_rst.clicked.connect(self._confirm_reset)

        u_row.addWidget(b_cfg)
        u_row.addWidget(b_rst)
        l_util.addLayout(u_row)
        lay.addWidget(c_util)

        lay.addStretch(1)
        self.refresh_scripts_list()
        return page

    def refresh_scripts_list(self):
        if not hasattr(self, "scripts_list"):
            return
        self.scripts_list.clear()
        for s in self.cfg.get("startup_scripts", []):
            state = "Enabled" if s.get("enabled", True) else "Disabled"
            self.scripts_list.addItem(f"[{state}]  {Path(s['path']).name}  —  {s['path']}")

    def _add_startup_script(self):
        f, _ = QFileDialog.getOpenFileName(
            self,
            "Choose Startup Script or App",
            "",
            "Scripts & Apps (*.py *.bat *.cmd *.ps1 *.exe *.lnk);;All files (*)",
        )
        if not f:
            return
        self.cfg["startup_scripts"].append({"path": str(Path(f)), "enabled": True})
        self.on_save()
        self.refresh_scripts_list()

    def _toggle_startup_script(self):
        idx = self.scripts_list.currentRow()
        if idx < 0:
            return
        s = self.cfg["startup_scripts"][idx]
        s["enabled"] = not s.get("enabled", True)
        self.on_save()
        self.refresh_scripts_list()
        self.scripts_list.setCurrentRow(idx)

    def _run_startup_script(self):
        idx = self.scripts_list.currentRow()
        if idx < 0:
            return
        launch_target(self.cfg["startup_scripts"][idx]["path"])

    def _remove_startup_script(self):
        idx = self.scripts_list.currentRow()
        if idx < 0:
            return
        del self.cfg["startup_scripts"][idx]
        self.on_save()
        self.refresh_scripts_list()

    def _confirm_reset(self):
        ans = QMessageBox.question(
            self,
            "Reset DeskAura Settings",
            "Reset layout, icon styling, and taskbar settings to defaults? (Your dock apps will be kept.)",
        )
        if ans == QMessageBox.Yes:
            self.reset_requested.emit()

    def sync_from_cfg(self):
        if hasattr(self, "_dock_en_sw"):
            self._dock_en_sw.blockSignals(True)
            self._dock_en_sw.setChecked(bool(self.cfg.get("dock_enabled", True)))
            self._dock_en_sw.blockSignals(False)
        if hasattr(self, "_empty_sw"):
            self._empty_sw.blockSignals(True)
            self._empty_sw.setChecked(bool(self.cfg.get("show_empty_hint", True)))
            self._empty_sw.blockSignals(False)
        if hasattr(self, "_auto_sw"):
            self._auto_sw.blockSignals(True)
            self._auto_sw.setChecked(autostart_enabled())
            self._auto_sw.blockSignals(False)
        if hasattr(self, "_pos_btns"):
            cur_pos = self.cfg.get("position", "bottom")
            for k, btn in self._pos_btns.items():
                btn.setChecked(k == cur_pos)
        if hasattr(self, "_layer_btns"):
            cur_layer = self.cfg.get("layer_mode", "desktop")
            for k, btn in self._layer_btns.items():
                btn.setChecked(k == cur_layer)
        if hasattr(self, "_theme_btns"):
            cur_theme = self.cfg.get("theme", "system")
            for k, btn in self._theme_btns.items():
                btn.blockSignals(True)
                btn.setChecked(k == cur_theme)
                btn.blockSignals(False)
        apply_titlebar_theme(int(self.winId()), is_dark())
        self.refresh_apps_list()
        self.refresh_scripts_list()
