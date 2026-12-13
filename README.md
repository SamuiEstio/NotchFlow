# NotchFlow

A sleek macOS Notch & Dynamic Island utility for Windows 10/11, inspired by **NotchPixel** and **The Boring Notch**.

## Features

- **Mac Notch & Dynamic Island Modes**: Switch between a top-bezel MacBook-style notch (with concave outer curves) or a floating Dynamic Island pill, with **Pure Black (OLED)**, **Matte**, **Graphite**, and **Liquid Glass** surfaces plus adjustable corner roundness (`0–100%`) and 120 FPS damped spring animations.
- **Live Activities & Boring Notch HUDs**: Displays mini album art + animated equalizer (`Bars` / `Dots` / `Wave`), live **Volume** and **Charging** HUD progress bars on key press or power plug-in, Focus Timer countdowns, file-shelf badge, or clock & battery status.
- **Now Playing Media Hub**: Integrates with Windows Global System Media Transport Controls (Spotify, Chrome/YouTube, Edge, Apple Music, VLC) with album art, ambient color glow, timeline scrubbing, transport controls, and scroll-wheel volume on the collapsed pill.
- **Drag-and-Drop File Shelf + Wi-Fi QR Share + Capture**: Drag files onto the notch to stash them, drag cards *out* into any app, take instant **Screenshots** / **Snips**, or click **QR** to share files to your phone over local Wi-Fi.
- **Pull-Out Modular Desktop Widgets**: Drag **Weather**, **System Stats**, **Calendar**, **Focus Timer**, or **Quick Note** tiles out of the notch onto your desktop (scroll to resize, right-click to lock/pin/return to notch), plus an optional Day/Clock desktop widget.
- **Quick Camera Mirror**: Privacy-first rounded webcam preview that activates only when the Mirror tab is open, with horizontal flip and **Snap to Shelf**.
- **Clipboard History**: Tracks copied text, links, images, and files with category filter pills, search, pinning, and one-click copy.
- **6-Category Settings & Global Hotkeys**: Organized customization for General, Appearance, Position & Size, Media & Pill, Widgets, and Clipboard & Keys (`Ctrl+Alt+M` Mic Mute, `Ctrl+Alt+Space` Toggle Notch, `Ctrl+Alt+V` Clipboard).

## Quick Start

### Build & Install Windows App
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\build_app.bat
powershell -ExecutionPolicy Bypass -File .\scripts\install_app.ps1
```

### Run from Source
Double-click **`NotchFlow.vbs`** (no console window) or **`run.bat`**, or run:
```powershell
.\.venv\Scripts\python.exe -m notchflow.main
```

## Running Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
