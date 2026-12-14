"""Screen region selection and capture, per session type."""
import os, re, shutil, subprocess, tempfile, time
from PIL import Image


def session():
    kind = os.environ.get("XDG_SESSION_TYPE", "")
    desk = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if kind == "x11":
        return "x11"
    if any(d in desk for d in ("sway", "hyprland", "wlroots", "river")):
        return "wlroots"
    if "kde" in desk:
        return "kde"
    if "gnome" in desk:
        return "gnome"
    return "x11" if os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY") else "gnome"


def need(tool, pkg=None):
    if not shutil.which(tool):
        raise SystemExit(f"ispy: '{tool}' not found, install the '{pkg or tool}' package")
    return tool


def run(*cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"ispy: {cmd[0]} failed (cancelled?): {p.stderr.strip()}")
    return p.stdout.strip()


def _tmp():
    return tempfile.NamedTemporaryFile(suffix=".png", delete=False).name


def _open(path):
    img = Image.open(path).convert("RGB")
    os.unlink(path)
    return img


def _portal_full():
    """Full screenshot via org.freedesktop.portal.Screenshot (uses gdbus)."""
    need("gdbus", "glib2")
    token = f"ispy{os.getpid()}"
    mon = subprocess.Popen(["gdbus", "monitor", "--session", "--dest", "org.freedesktop.portal.Desktop"],
                           stdout=subprocess.PIPE, text=True)
    time.sleep(0.3)  # let the monitor subscribe before the request fires
    try:
        run("gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop",
            "--object-path", "/org/freedesktop/portal/desktop",
            "--method", "org.freedesktop.portal.Screenshot.Screenshot", "",
            f"{{'handle_token': <'{token}'>, 'interactive': <false>}}")
        for line in mon.stdout:
            if token in line and "Response" in line:
                m = re.search(r"'uri': <'file://([^']+)'>", line)
                if not m:
                    raise SystemExit("ispy: screenshot portal denied the request")
                return _open(m.group(1))
    finally:
        mon.kill()


def full_shot(kind):
    """Whole desktop, for GNOME/KDE where only full or interactive capture exists."""
    out = _tmp()
    if kind == "kde" and shutil.which("spectacle"):
        run("spectacle", "-b", "-n", "-f", "-o", out)
    elif kind == "gnome" and shutil.which("gnome-screenshot"):
        run("gnome-screenshot", "-f", out)
    else:
        os.unlink(out)
        return _portal_full()
    return _open(out)


def overlay(img):
    """Show img fullscreen, let the user drag a box. Returns 'x,y,w,h' in img pixels."""
    try:
        from PyQt6.QtCore import Qt, QRect
        from PyQt6.QtGui import QImage, QPainter, QPixmap, QColor, QPen
        from PyQt6.QtWidgets import QApplication, QWidget
    except ImportError:
        raise SystemExit("ispy: region select needs PyQt6: pipx inject ispy PyQt6")
    app = QApplication([])
    data = img.tobytes()
    pix = QPixmap.fromImage(QImage(data, img.width, img.height, img.width * 3, QImage.Format.Format_RGB888))
    virt = app.primaryScreen().virtualGeometry()
    k = img.width / virt.width()  # spectacle renders the whole desktop at one scale (the highest DPR)
    box, wins = {}, []

    def src(r):  # global logical rect -> screenshot pixels
        return QRect(round((r.x() - virt.x()) * k), round((r.y() - virt.y()) * k), round(r.width() * k), round(r.height() * k))

    class W(QWidget):  # one fullscreen window per monitor, sharing the box in global coords
        def __init__(self, screen):
            super().__init__()
            self.geo = screen.geometry()
            self.setScreen(screen)
            self.setGeometry(self.geo)
            self.setCursor(Qt.CursorShape.CrossCursor)

        def paintEvent(self, e):
            p = QPainter(self)
            p.drawPixmap(self.rect(), pix, src(self.geo))
            p.fillRect(self.rect(), QColor(0, 0, 0, 80))
            if "a" in box:
                r = QRect(box["a"], box["b"]).normalized()
                local = r.translated(-self.geo.topLeft())
                p.drawPixmap(local, pix, src(r))
                p.setPen(QPen(QColor("red"), 2)); p.drawRect(local)

        def _g(self, e):
            return e.position().toPoint() + self.geo.topLeft()

        def mousePressEvent(self, e):
            box["a"] = box["b"] = self._g(e); [w.update() for w in wins]

        def mouseMoveEvent(self, e):
            box["b"] = self._g(e); [w.update() for w in wins]

        def mouseReleaseEvent(self, e):
            r = src(QRect(box["a"], box["b"]).normalized())
            if r.width() > 4 and r.height() > 4:
                box["r"] = f"{r.x()},{r.y()},{r.width()},{r.height()}"
                app.quit()

        def keyPressEvent(self, e):
            if e.key() == Qt.Key.Key_Escape:
                app.quit()

    for screen in app.screens():
        wins.append(W(screen)); wins[-1].showFullScreen()
    app.exec()
    if "r" not in box:
        raise SystemExit("ispy: selection cancelled")
    return box["r"]


def select(kind):
    """Interactive region pick. Returns 'x,y,w,h'."""
    if kind == "x11":
        return run(need("slop"), "-f", "%x,%y,%w,%h")
    if kind == "wlroots":
        return run(need("slurp"), "-f", "%x,%y,%w,%h")
    return overlay(full_shot(kind))  # GNOME/KDE tools give no coordinates, so draw our own picker


def grab(kind, region):
    x, y, w, h = map(int, region.split(","))
    if kind == "x11":
        import mss
        with mss.mss() as s:
            shot = s.grab({"left": x, "top": y, "width": w, "height": h})
            return Image.frombytes("RGB", shot.size, shot.rgb)
    if kind == "wlroots":
        out = _tmp()
        run(need("grim"), "-g", f"{x},{y} {w}x{h}", out)
        return _open(out)
    return full_shot(kind).crop((x, y, x + w, y + h))
