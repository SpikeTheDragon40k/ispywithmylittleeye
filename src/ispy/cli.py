"""ispy: answer the quiz question in a screen region."""
import argparse, json, os, re, shutil, subprocess, sys, time, tomllib
from pathlib import Path
import imagehash
from . import capture
from .backends import BACKENDS

CONFIG = Path.home() / ".config/ispy/config.toml"
HISTORY = Path.home() / ".local/share/ispy/history.jsonl"


def load():
    return tomllib.loads(CONFIG.read_text()) if CONFIG.exists() else {}


def save(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    # Filter out any keys that look like secrets for security
    cfg = {k: v for k, v in cfg.items() if not ("key" in k.lower() or "secret" in k.lower())}
    CONFIG.write_text("".join(f"{k} = {v!r}\n".replace("'", '"') if isinstance(v, str)
                              else f"{k} = {str(v).lower() if isinstance(v, bool) else v}\n"
                              for k, v in cfg.items()))


def secure_history():
    """Apply restrictive permissions to the history file after writing."""
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    # Ensure history file exists and has secure permissions (owner read/write only: 0o600 = -rw-------)
    HISTORY.touch()
    try:
        os.chmod(HISTORY, 0o600)
    except Exception:
        pass


def notify(title, body="", nid=None, urgency="normal"):
    """Show or replace a notification; returns its id for replacing later."""
    if not shutil.which("notify-send"):
        return None
    cmd = ["notify-send", "-a", "ispy", "-p", "-u", urgency] + (["-r", nid] if nid else []) + [title, body]
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip() or None


def answer(backend, img, cfg):
    nid = notify("🔍 thinking…")
    try:
        res = backend(img, cfg)
        # Sanitize response to prevent HTML/JavaScript injection from model output
        res["answer"] = re.sub(r'<script|javascript:|on\w+\s*=', '', res["answer"], flags=re.IGNORECASE)
        res["reason"] = re.sub(r'<script|javascript:|on\w+\s*=', '', res["reason"], flags=re.IGNORECASE)
    except SystemExit as e:
        notify("ispy failed", str(e), nid, "critical")
        raise
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY.open("a") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S")} | res) + "\n")
    # Apply secure permissions to history file
    try:
        os.chmod(HISTORY, 0o600)
    except Exception:
        pass
    unsure = res["confidence"] < cfg.get("unsure_below", 0.6)
    title = ("⚠ unsure: " if unsure else "") + res["answer"]
    print(f"Q: {res['question']}\nA: {title}  ({res['confidence']:.0%})\n   {res['reason']}")
    notify(title, res["reason"], nid, "critical" if unsure else "normal")
    clip = ["wl-copy"] if shutil.which("wl-copy") else ["xclip", "-selection", "clipboard"] if shutil.which("xclip") else None
    if clip:
        subprocess.run(clip, input=res["answer"].encode())


def main():
    ap = argparse.ArgumentParser(prog="ispy", description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--backend", choices=BACKENDS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("select", parents=[common], help="pick a region and save it")
    sn = sub.add_parser("snap", parents=[common], help="capture the saved region and answer it")
    sn.add_argument("--select", action="store_true", help="pick the region first")
    sub.add_parser("history", help="window listing every answer given")
    w = sub.add_parser("watch", parents=[common], help="answer whenever the region changes (X11/wlroots)")
    w.add_argument("-n", "--interval", type=float)
    a = ap.parse_args()

    if a.cmd == "history":
        from .history import show_history
        return show_history(HISTORY)
    cfg, kind = load(), capture.session()
    backend = BACKENDS[a.backend or cfg.get("backend", "claude-cli")]
    if a.cmd == "select" or getattr(a, "select", False):
        cfg["region"] = capture.select(kind)
        save(cfg)
        print(f"region {cfg['region']} saved to {CONFIG}", file=sys.stderr)
        if a.cmd == "select":
            return
    if "region" not in cfg:
        sys.exit("ispy: no region saved, run 'ispy select' first")
    if a.cmd == "snap":
        return answer(backend, capture.grab(kind, cfg["region"]), cfg)
    if kind not in ("x11", "wlroots"):
        sys.exit("ispy: watch needs silent capture (X11 or wlroots); use 'ispy snap' on a hotkey instead")
    last = None
    while True:
        img = capture.grab(kind, cfg["region"])
        h = imagehash.phash(img)
        if last is None or h - last > cfg.get("hash_threshold", 6):
            last = h
            answer(backend, img, cfg)
        time.sleep(a.interval or cfg.get("interval", 2))
