<div align="center">
  <img src="assets/banner.svg" alt="DeskAura — Desktop Dock & Taskbar Studio" width="100%">
</div>

<h1 align="center">DeskAura</h1>

<p align="center">
  A modern, open-source <b>desktop dock</b> and <b>Windows taskbar studio</b>.<br>
  Customize a floating launcher for your apps, then make the Windows taskbar truly yours.
</p>

<p align="center">
  <a href="https://github.com/OBITOLZ0X/DeskAura/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/OBITOLZ0X/DeskAura?style=flat-square&sort=semver"></a>
  <a href="https://github.com/OBITOLZ0X/DeskAura/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/OBITOLZ0X/DeskAura/total?style=flat-square&color=2563eb"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?style=flat-square&logo=windows11&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="PySide6" src="https://img.shields.io/badge/GUI-PySide6-41CD52?style=flat-square&logo=qt&logoColor=white">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>
  <a href="https://github.com/OBITOLZ0X/DeskAura/actions/workflows/release.yml"><img alt="Build" src="https://github.com/OBITOLZ0X/DeskAura/actions/workflows/release.yml/badge.svg"></a>
  <img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square">
</p>

<p align="center">
  <a href="#download">Download</a> ·
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#build-from-source">Build</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

---

> **v2.1.0 — the theming update.** Dark & light modes, a theme-aware dock, and a
> cleaner repository. Everything is rebuilt and released automatically on every tag.

## Features

| Floating dock | Taskbar studio |
|---|---|
| Drag apps, folders, files or shortcuts onto the dock | Clear, acrylic, blur and opaque taskbar modes |
| Rounded "squircle" icons with optional tiles | Custom tint colour and opacity |
| macOS-style hover magnification with tuned easing | Automatically switch style when a window is maximized |
| Modern floating app-name pills | Works on every monitor (`Shell_SecondaryTrayWnd`) |
| Per-app custom icon, rename, reorder and remove | Native Windows 11 XAML taskbar support |
| Snap to any edge, free-float, lock position | Restores the stock taskbar when DeskAura quits |

| Themes | Windows integration |
|---|---|
| **System**, **Dark** and **Light** modes | Desktop layer that survives **Win + D / Show Desktop** |
| Live switching — no restart required | Always-on-top and auto-hide layers with edge peeking |
| Theme-aware dock glass, tooltips and menus | Dark native title bar on Windows 10 2004+ |
| Follows Windows automatically in System mode | Registered in **Task Manager → Startup apps** |
| Bilingual-friendly, crisp Segoe UI typography | Silent background start (no console window) |
| JSON config you can back up or sync | Startup scripts launched after boot |

## Screenshots

Theme-aware previews — GitHub shows the one that matches your colour scheme.

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/settings-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/settings-light.png">
    <img src="assets/settings-dark.png" alt="DeskAura settings window" width="88%">
  </picture>
  <br><br>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/preview-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/preview-light.png">
    <img src="assets/preview-dark.png" alt="DeskAura dock on the desktop" width="100%">
  </picture>
</div>

## Download

Grab the latest **portable** build from the [Releases page](https://github.com/OBITOLZ0X/DeskAura/releases/latest).

| Package | Size | Notes |
|---|---|---|
| `DeskAura-v2.1.x-windows-x64.zip` | ~49 MB | Portable. No installer, no Python required. |

1. Download and extract the ZIP anywhere (for example `C:\Program Files\DeskAura`).
2. Run **`DeskAura.exe`**.
3. The dock appears at the bottom of your screen, and the settings window opens the
   first time. Add apps by dragging them onto the dock.

> **Windows SmartScreen:** builds are not code-signed, so Windows may show
> *"Windows protected your PC"*. Click **More info → Run anyway**, or build it
> yourself from source — the steps are below.

## Build from source

**Requirements**

- Windows 10 or 11 (64-bit)
- [Python 3.10+](https://www.python.org/downloads/) with `pythonw.exe`
- Optional: Visual Studio 2022 Build Tools, for the Windows 11 taskbar engine

```powershell
git clone https://github.com/OBITOLZ0X/DeskAura.git
cd DeskAura

python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# Run straight from source
pythonw deskaura.py
```

**Build the portable app**

```powershell
pip install pyinstaller

# Optional but recommended on Windows 11: build the native taskbar TAP DLL.
# Run this from an "x64 Native Tools Command Prompt for VS 2022":
native\build.bat

pyinstaller --noconfirm DeskAura.spec
# -> dist\DeskAura\DeskAura.exe
```

The native DLL is optional: without it, the dock still works and the taskbar falls
back to the classic blur/tint API.

**Optional: compile the source launcher** (tiny `.exe` that starts `pythonw.exe`
without a console window):

```powershell
csc /target:winexe /win32icon:assets\deskaura.ico /out:DeskAura.exe launcher\DeskAuraLauncher.cs
```

## Configuration

Settings are stored in a plain JSON file — easy to inspect, back up or sync:

```
%APPDATA%\DeskAura\config.json
```

| Key | Default | Description |
|---|---|---|
| `theme` | `system` | `system`, `dark` or `light` |
| `position` | `bottom` | `bottom`, `top`, `left`, `right`, `free` |
| `free_pos` | `null` | `[x, y]` when the dock is free-floating |
| `layer_mode` | `desktop` | `desktop`, `top`, `autohide` |
| `screen_index` | `0` | Monitor to place the dock on |
| `edge_margin` | `18` | Distance from the screen edge (px) |
| `edge_align` | `50` | Position along the edge (0–100 %) |
| `icon_size` | `48` | Base icon size (28–96 px) |
| `icon_roundness` | `26` | 0 = square, 26 = squircle, 50 = circle |
| `icon_tile` | `none` | `none`, `dark`, `light`, `frost` backing tile |
| `gap` | `12` | Space between icons (px) |
| `max_scale` | `1.25` | Hover zoom strength (1.0–1.8×) |
| `hover_zoom_enabled` | `true` | Enable magnification |
| `show_tooltips` | `true` | Floating app-name labels |
| `bg_style` | `auto` | `auto`, `none`, `dark_glass`, `light_glass`, `midnight` |
| `bg_opacity` | `55` | Dock backdrop opacity (10–95 %) |
| `corner_radius` | `20` | Dock backdrop corner radius |
| `lock_position` | `false` | Disable dragging the dock |
| `items` | `[]` | `[{ "name": ..., "path": ..., "icon": ... }]` |
| `startup_scripts` | `[]` | `[{ "path": ..., "enabled": true }]` |
| `tb_enabled` | `true` | Enable taskbar customization |
| `tb_mode` | `clear` | `clear`, `acrylic`, `blur`, `opaque` |
| `tb_opacity` | `0` | Taskbar tint opacity |
| `tb_color` | `#000000` | Taskbar tint colour |
| `tb_dynamic_max` | `false` | Change style when a window is maximized |
| `tb_max_mode` | `acrylic` | Style used while maximized |

Invalid values are clamped on load, so a hand-edited file can never crash the app.

## How it works

- **Desktop layer.** The dock is a frameless, no-activate tool window that is kept
  immediately above `Progman`/`WorkerW` and below normal app windows, which is why it
  stays visible through **Win + D**. A 120 ms timer re-syncs the Z-order.
- **Auto-hide.** A 16 ms timer animates the dock off-screen unless the cursor is near
  the configured edge.
- **Taskbar on Windows 11.** The taskbar is XAML, so a classic accent policy is not
  enough. DeskAura injects `DeskAuraTaskbarTAP.dll` into `explorer.exe` through
  `InitializeXamlDiagnosticsEx` and repaints the `TaskbarFrame` brush. That is the same
  technique used by TranslucentTB.
- **Themes.** `theme.py` is the single source of truth: palettes feed the Qt stylesheet,
  the native `QPalette`, the dock's glass/tooltip painting, and the native dark title bar.

## Project structure

```
DeskAura/
├── deskaura.py                  # app entry point: dock, tray, IPC, config
├── settings_ui.py               # settings window (5 pages, custom widgets)
├── theme.py                     # dark/light palettes, stylesheet, version
├── win_helpers.py               # Win32: icons, Z-order, taskbar, registry
├── assets/
│   ├── deskaura.ico             # app icon
│   ├── banner.svg               # README banner
│   └── preview-*.png            # generated screenshots
├── launcher/DeskAuraLauncher.cs # silent pythonw launcher (optional)
├── native/                      # Windows 11 XAML taskbar TAP (C++)
├── tools/make_screenshots.py    # regenerate README screenshots
├── DeskAura.spec                # PyInstaller build
└── .github/workflows/release.yml# CI: build + publish releases
```

## Troubleshooting

<details>
<summary><b>The taskbar style does not change on Windows 11</b></summary>

Make sure `DeskAuraTaskbarTAP.dll` sits next to `DeskAura.exe` (or in `_internal\`).
The XAML diagnostics API is only available on newer Windows 11 builds; on unsupported
builds DeskAura silently falls back to the classic accent policy.
</details>

<details>
<summary><b>Antivirus flags the app</b></summary>

The taskbar engine injects a signed-out DLL into `explorer.exe`, which some scanners
treat as suspicious. Disable **"Transparent Windows Taskbar"** if you do not need it,
or build the DLL and app yourself. Source is fully available.
</details>

<details>
<summary><b>Dock disappears when I press Win + D</b></summary>

Set *Position & Layer → Window Layer* to **Desktop Only**. That mode is specifically
built to survive Show Desktop.
</details>

<details>
<summary><b>DeskAura starts twice / settings do not open</b></summary>

Only one instance can run. Launching it again sends an IPC message that opens the
settings window of the running instance.
</details>

<details>
<summary><b>Auto-start entry</b></summary>

Registered under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` as `DeskAura`,
so it appears in **Task Manager → Startup apps**. Toggle it in settings or from the tray.
</details>

## Contributing

Contributions are welcome — bug reports, feature ideas, translations and pull requests.

1. Fork the repository and create a branch: `git checkout -b feature/my-idea`
2. Keep the existing style: type hints for new helpers, small focused functions,
   and no new third-party dependencies without discussion.
3. Regenerate screenshots if you change the UI: `python tools/make_screenshots.py`
4. Open a pull request describing **what** changed and **why**.

Please open an issue first for large features. If DeskAura is useful to you, a ⭐ helps
other people find it.

## License

Released under the [MIT License](LICENSE).
PySide6/Qt are licensed under the LGPLv3 — see their respective projects.

---

<div align="center">
<b>DeskAura</b> — make Windows feel like yours.<br>
<sub>Built with Python, PySide6 and a little bit of C++.</sub>
</div>

---

### نبذة بالعربية

**DeskAura** تطبيق مفتوح المصدر لويندوز 10 و11 يضيف دوك (شريط أيقونات عائم) بتصميم
عصري، ويمنحك التحكم الكامل في شفافية شريط المهام. يدعم الوضعين الداكن والفاتح مع
متابعة إعدادات ويندوز تلقائيًا، وتحجيم الأيقونات عند المرور، والطبقات التي تبقى
ظاهرة بعد الضغط على Win + D، وتشغيلًا صامتًا مع بدء النظام. البرنامج مجاني ومفتوح
المصدر برخصة MIT — يمكنك تحميل النسخة الجاهزة من صفحة الإصدارات أو بناء المشروع بنفسك.
