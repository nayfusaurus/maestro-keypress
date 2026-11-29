<div align="center">
  <img src="assets/maestro-logo-no-bg-01.png" alt="Maestro" width="500"/>

  <h3>🎹 Automated MIDI Piano Player for Games</h3>
  <p><em>Turn any MIDI file into beautiful in-game piano performances</em></p>

  [![CI](https://github.com/nayfusaurus/maestro-keypress/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/nayfusaurus/maestro-keypress/actions/workflows/ci.yml)
  [![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
  [![License: MPL 2.0](https://img.shields.io/badge/License-MPL_2.0-blue.svg)](LICENSE)
  [![GitHub release](https://img.shields.io/github/v/release/nayfusaurus/maestro-keypress)](https://github.com/nayfusaurus/maestro-keypress/releases/latest)
  [![Maestro.exe downloads for the latest release](https://img.shields.io/github/downloads/nayfusaurus/maestro-keypress/latest/Maestro.exe?label=latest%20release%20downloads&displayAssetName=false)](https://github.com/nayfusaurus/maestro-keypress/releases/latest)
  [![Maestro.exe downloads across all releases](https://img.shields.io/github/downloads/nayfusaurus/maestro-keypress/Maestro.exe?label=all-time%20downloads&displayAssetName=false)](https://github.com/nayfusaurus/maestro-keypress/releases)
  [![Windows desktop](https://img.shields.io/badge/platform-Windows-0078D4)](#-quick-start)
  [![Lint and format with Ruff](https://img.shields.io/badge/lint%20and%20format-Ruff-6042A6)](.github/workflows/ci.yml)
  [![Built with Claude](https://img.shields.io/badge/Built%20with-Claude-blueviolet)](https://claude.ai)

  <p>
    <a href="https://github.com/nayfusaurus/maestro-keypress/releases/latest">📦 Download Latest</a> •
    <a href="#-quick-start">🚀 Quick Start</a> •
    <a href="https://github.com/nayfusaurus/maestro-keypress/issues">🐛 Report Issue</a> •
    <a href="https://ko-fi.com/nayfusaurus">💖 Support</a>
  </p>
</div>

---

## 💖 Support

If you find Maestro useful, consider:

- ⭐ **Star this repo** on GitHub
- 💰 **[Support on Ko-fi](https://ko-fi.com/nayfusaurus)** - Buy me a coffee!
- 🐛 **Report bugs** to help improve the project
- 📢 **Share** with friends who play these games

---

## ✨ Highlights

- 🎮 **Multi-game support** - Works with Heartopia, Where Winds Meet, and Once Human
- 🎹 **8 keyboard layouts** - Heartopia (5), Where Winds Meet (2), Once Human (1)
- ⚡ **Smart MIDI processing** - Auto-validation, transpose, and compatibility checking
- 🎨 **Modern GUI** - Dark/light themes, icon sidebar navigation, multi-page layout
- 🎯 **Event-driven playback** - Precise timing with chord support and MIDI duration tracking
- 📊 **Playback stats** - Track most-played songs, notes, keys, and chords across sessions
- **Optional usage reporting** - Review the fields at first launch and change sharing in Settings → Privacy & usage. [Reporting and hosting details](cloudflare/README.md)
- 🔒 **Production-ready** - Windows tests, type-checked with mypy, security-scanned, pinned dependencies
- 🪟 **Windows executable** - Standalone `.exe` for easy distribution

---

## 🚀 Quick Start

### For End Users (Windows)

1. **[Download the latest release](https://github.com/nayfusaurus/maestro-keypress/releases/latest)** (`Maestro.exe`)
2. **Add MIDI files** to a folder (any `.mid` or `.midi` files)
3. **Run `Maestro.exe`** and select your songs folder
4. **Click Play** (or press **F2**) and watch the magic! ✨

The window auto-minimizes and plays your song after a 3-second countdown.

For setup, Windows builds, testing, and acknowledgments, see the [contributor guide](CONTRIBUTING.md).

---

## ⚙️ Features

### 🎵 Playback
- **Event-driven engine** with precise MIDI timing
- **Chord support** - Multiple keys pressed simultaneously
- **Speed control** - 0.5x to 2.0x playback speed
- **Auto-transpose** - Shift out-of-range notes into playable range
- **Sharp handling** - Skip or snap to nearest natural note (15-key layouts)
- **Multi-tempo support** - Handles MIDI files with tempo changes
- **Window focus detection** - Auto-pauses when game window loses focus (Windows)
- **Stuck key protection** - Ensures all keys are released on exit

### 🖥️ User Interface
- **Multi-page layout** - Icon sidebar navigation (Dashboard, Settings, Info, Log, Stats)
- **Dark/Light themes** - Catppuccin Mocha (dark) and Latte (light) with toggle switch
- **MIDI validation** - Real-time scan with color-coded status (green/red/gray)
- **Song information** - Duration, BPM, note count, and compatibility percentage
- **Favorites system** - Star your favorite songs (sorted first)
- **Recently played** - Quick access to your last 20 songs
- **Search/filter** - Find songs instantly by name
- **Progress bar** - Visual playback position with time display (M:SS / M:SS)
- **Piano roll preview** - Optional lookahead panel showing upcoming notes
- **Hotkey remapping** - Press-to-bind configuration with conflict detection
- **Settings persistence** - All preferences saved between sessions

### 📊 Statistics
- **Playback stats page** - See your most-played songs, musical notes, keyboard keys, and chords
- **Per-game-mode breakdown** - Compare stats across Heartopia, Where Winds Meet, and Once Human
- **Chord detection** - Automatically detects and ranks chord patterns (notes within 50ms)
- **Reset stats** - Clear all stats and start fresh with one click

### 🎮 Game Support
- **Heartopia** - 5 keyboard layouts (22-key full, 15-key double/triple, drums, xylophone)
- **Where Winds Meet** - DirectInput support, 36-key (Shift/Ctrl modifiers) and 21-key (naturals only) layouts
- **Once Human** - DirectInput support, single-octave keys with Shift/Ctrl octave switching

### 🛡️ Quality & Performance
- **Event caching** - Reuses built events when only speed changes
- **Incremental validation** - Uses mtime caching to skip unchanged files
- **Type-safe** - Full mypy type checking
- **Security scanned** - pip-audit checks for vulnerabilities (CI)
- **Pinned dependencies** - Locked versions for reproducibility
- **Comprehensive tests** - Automated playback and interface tests

---

## 🎮 Supported Games

<details>
<summary><b>Heartopia</b> - 5 Keyboard Layouts</summary>

Uses **pynput** for keyboard simulation. Supports 5 distinct key layouts:

### 22-key (Full) Layout
3 octaves (C3-C6) with sharps/flats. Maps MIDI notes to Heartopia's full piano.

| Octave | DO  | DO# | RE  | RE# | MI  | FA  | FA# | SOL | SOL# | LA  | LA# | SI  |
|--------|-----|-----|-----|-----|-----|-----|-----|-----|------|-----|-----|-----|
| High   | Q   | 2   | W   | 3   | E   | R   | 5   | T   | 6    | Y   | 7   | U   |
| Mid    | Z   | S   | X   | D   | C   | V   | G   | B   | H    | N   | J   | M   |
| Low    | ,   | L   | .   | ;   | /   | O   | 0   | P   | -    | [   | =   | ]   |

Plus `I` for the highest DO (C6).

### 15-key Double Row
2 octaves (C4-C6), natural notes only. Keys: **A-J** (bottom) + **Q-I** (top).

Sharp handling: Skip or snap to nearest natural (configurable in Settings).

### 15-key Triple Row
2 octaves (C4-C6), natural notes only. Keys: **Y-P** / **H-;** / **N-/**.

### Conga/Cajon (8-key)
Chromatic mapping for drum sounds. MIDI 60-67 (C4-G4).

**Top row:** Y (60), U (61), I (62), O (63)
**Bottom row:** H (64), J (65), K (66), L (67)

Transpose and sharp handling disabled (chromatic mapping).

### Xylophone (8-key)
Natural notes only (C major scale). MIDI 60-72 (C4-C5).

**Keys:** A (C4), S (D4), D (E4), F (F4), G (G4), H (A4), J (B4), K (C5)

Transpose and sharp handling disabled.

</details>

<details>
<summary><b>Where Winds Meet</b> - 36-key and 21-key Layouts</summary>

Uses **DirectInput** (pydirectinput) for keyboard simulation. Two layout options:

**36-key (Full)** — All 12 chromatic notes per octave using two modifiers:

| Octave | C | D | E | F | G | A | B |
|--------|---|---|---|---|---|---|---|
| High   | Q | W | E | R | T | Y | U |
| Medium | A | S | D | F | G | H | J |
| Low    | Z | X | C | V | B | N | M |

- **Shift** (raise pitch): C# = Shift+C key, F# = Shift+F key, G# = Shift+G key
- **Ctrl** (lower pitch): Eb = Ctrl+E key, Bb = Ctrl+B key

**21-key (Naturals)** — 7 natural notes per octave, no modifiers. Sharp handling: skip or snap to nearest natural.

Notes outside MIDI 48-83 can be auto-transposed.

</details>

<details>
<summary><b>Once Human</b> - Modifier-Based Octave Switching</summary>

Uses **DirectInput** (pydirectinput) for keyboard simulation. Single-octave keyboard with Shift/Ctrl for octave switching.

**White keys (naturals):** Q=C, W=D, E=E, R=F, T=G, Y=A, U=B

**Black keys (accidentals):** 2=C#, 3=D#, 5=F#, 6=G#, 7=A#

| Modifier | Octave  | MIDI Range |
|----------|---------|------------|
| Ctrl     | Low (3) | 48-59      |
| None     | Mid (4) | 60-71      |
| Shift    | High (5)| 72-83      |

All 36 chromatic notes (C3-B5) are directly playable. Notes outside range can be auto-transposed.

</details>

---

## 🎹 Usage

### Hotkeys (Configurable)

Default hotkeys (can be remapped in Settings):

| Key       | Action                          |
|-----------|---------------------------------|
| **F2**    | Play selected song              |
| **F3**    | Stop playback                   |
| **Escape** | Emergency stop (always active)  |
| **Ctrl+C** | Exit application                |

### Song Picker Features

1. **Browse** - Select your MIDI files folder
2. **Search** - Filter songs by name in real-time
3. **Validation** - Color-coded status indicators:
   - 🟢 **Green** - Valid, ready to play
   - 🔴 **Red** - Invalid or incompatible
   - ⚪ **Gray** - Pending validation
4. **Song Info** - View duration, BPM, note count, compatibility %
5. **Favorites** - Click the ★ to mark favorites (sorted first)
6. **Speed Slider** - Adjust playback speed (0.5x - 2.0x)
7. **Settings** - Configure transpose, sharp handling, hotkeys, and more

### Workflow

1. Drop `.mid` or `.midi` files into the songs folder
2. Run the app (`uv run maestro` or double-click `Maestro.exe`)
3. Select a song from the list
4. Click Play (or double-click the song)
5. The window auto-minimizes, countdown starts (3 seconds)
6. Maestro plays the song by simulating keyboard presses
7. Window restores when the song finishes

---

## 📜 License

Copyright © 2026 nayfusaurus. Maestro’s source code is licensed under the
[Mozilla Public License 2.0](LICENSE). Copies previously released under MIT
remain available under their original terms.

---

<div align="center">
  <p>Made with ❤️ for game music lovers</p>
  <p>
    <a href="#top">⬆️ Back to Top</a>
  </p>
</div>
