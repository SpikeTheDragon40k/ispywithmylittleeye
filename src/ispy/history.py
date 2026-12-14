"""History window: every answer ispy gave, newest first, live-updating."""
import json


def secure_history_path():
    """Apply secure permissions to history file after creation/modification."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    # Ensure only owner can read/write (0o600 = -rw-------)
    try:
        import os
        os.chmod(path, 0o600)
    except Exception:
        pass


def show_history(path):
    try:
        from PyQt6.QtCore import QFileSystemWatcher, Qt
        from PyQt6.QtGui import QColor
        from PyQt6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem, QHeaderView
    except ImportError:
        raise SystemExit("ispy: the history window needs PyQt6: pipx inject ispy PyQt6")
    app = QApplication([])
    cols = ["Time", "Question", "Possible answers", "Answer", "%", "Reason"]
    t = QTableWidget(0, len(cols))
    t.setWindowTitle("ispy history")
    t.setHorizontalHeaderLabels(cols)
    t.setWordWrap(True)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    h = t.horizontalHeader()
    for i, mode in enumerate([0, 1, 1, 1, 0, 1]):
        h.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch if mode else QHeaderView.ResizeMode.ResizeToContents)

    def load():
        rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()] if path.exists() else []
        t.setRowCount(len(rows))
        for r, d in enumerate(reversed(rows)):
            vals = [d.get("time", ""), d["question"], "\n".join(d.get("options", [])), d["answer"],
                    f"{d['confidence']:.0%}", d.get("reason", "")]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if d["confidence"] < 0.6:
                    item.setForeground(QColor("orange"))
                t.setItem(r, c, item)
        t.resizeRowsToContents()

    secure_history_path(path)
    load()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    watch = QFileSystemWatcher([str(path)])
    watch.fileChanged.connect(lambda _: (load(), watch.addPath(str(path))))  # re-add: some writers replace the file
    t.resize(1100, 600)
    t.show()
    app.exec()
