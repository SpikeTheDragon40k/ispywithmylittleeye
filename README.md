# ispy

Select a screen region holding a quiz question; `ispy` captures it, asks a backend, and shows the answer
(notification + clipboard + stdout).

```
ispy select                 # pick region, saved to ~/.config/ispy/config.toml
ispy snap                   # capture saved region and answer (bind this to a hotkey)
ispy snap --select          # pick + answer in one go
ispy watch -n 2             # re-answer when the region changes (X11 / wlroots only)
ispy history               # window with every answer given (live-updating)
ispy snap --backend ollama  # backends: claude-cli (default), claude-api, ollama
```

## Install

```
pipx install '.[overlay]'  # GNOME/KDE Wayland: PyQt6 region picker; add ,api for the claude-api backend
```

System tools by desktop (`notify-send` + `wl-copy`/`xclip` for output):

| | X11 | Sway/Hyprland | KDE Wayland | GNOME Wayland |
|---|---|---|---|---|
| Debian/Ubuntu | `apt install slop xclip libnotify-bin` | `apt install grim slurp wl-clipboard libnotify-bin` | `apt install kde-spectacle wl-clipboard libnotify-bin` | `apt install gnome-screenshot wl-clipboard libnotify-bin` |
| Fedora | `dnf install slop xclip libnotify` | `dnf install grim slurp wl-clipboard libnotify` | `dnf install spectacle wl-clipboard libnotify` | `dnf install gnome-screenshot wl-clipboard libnotify` |
| Arch | `pacman -S slop xclip libnotify` | `pacman -S grim slurp wl-clipboard libnotify` | `pacman -S spectacle wl-clipboard libnotify` | `pacman -S gnome-screenshot wl-clipboard libnotify` |

Backends: `claude-cli` needs [Claude Code](https://claude.com/claude-code) logged in. `claude-api` needs
`ANTHROPIC_API_KEY` (or `ant auth login`). `ollama` needs `ollama pull qwen2.5vl:7b`; for OCR mode also
`tesseract` and a text model (`ollama pull qwen2.5:7b`).

## Config (`~/.config/ispy/config.toml`)

```toml
region = "100,200,800,300"   # written by `ispy select`
backend = "claude-cli"
cli_model = "haiku"           # claude-cli: haiku (fast, light) | sonnet | opus (most accurate)
model = "claude-opus-5-5"     # claude-api
ollama_model = "qwen2.5vl:7b"
ollama_ocr = false            # true: tesseract -> ollama_text_model
ollama_text_model = "qwen2.5:7b"
interval = 2                  # watch, seconds
hash_threshold = 6            # watch, perceptual-hash distance that counts as "changed"
unsure_below = 0.6           # lower confidence: "⚠ unsure" + critical notification
```

Answers are logged to `~/.local/share/ispy/history.jsonl`; answers under `unsure_below` show in orange.

## Global shortcut

Use the full path from `which ispy` (shortcut daemons often lack `~/.local/bin` in PATH).

- **GNOME**: Settings → Keyboard → View and Customise Shortcuts → Custom Shortcuts → `+`, command `/home/you/.local/bin/ispy snap`.
- **KDE**: System Settings → Keyboard → Shortcuts → Add New → Command or Script, command `ispy snap`.
- **Sway** (`~/.config/sway/config`): `bindsym $mod+Shift+q exec ispy snap`
- **Hyprland** (`hyprland.conf`): `bind = SUPER SHIFT, Q, exec, ispy snap`

## Wayland limitations

Wayland forbids silent screen reads by ordinary apps.

- **Sway/Hyprland**: grim/slurp use wlroots' screencopy protocol, so everything works, including `watch`.
- **KDE / GNOME**: capture goes through spectacle / gnome-screenshot, else the xdg-desktop-portal Screenshot API,
  which may ask permission each time. `watch` is refused. Neither tool reports region coordinates, so `ispy select`
  shows a frozen full screenshot in ispy's own fullscreen picker (PyQt6): drag a box, Esc cancels. Each `snap` takes a full screenshot and crops it.
- With fractional scaling, coordinates are in screenshot pixels; re-run `ispy select` after changing scale or monitors.
