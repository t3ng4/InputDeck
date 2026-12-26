import os
import sys
import tempfile
import traceback
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication

from inputdeck import core, gui, recorder, theme

errors = []
sys.excepthook = lambda kind, exc, tb: errors.append(f"{kind.__name__}: {exc}")


class Device:
    def __init__(self, name, kind):
        self.name, self.kinds, self.kind_label = name, [kind], kind


def main() -> None:
    app = QApplication([])
    app.setStyle("Fusion")
    recorder.list_input_devices = lambda: ([Device("Demo Mouse " + "with a very long name " * 2, "mouse"),
                                            Device("Demo Keyboard", "keyboard")], 0)
    tmp = Path(tempfile.mkdtemp())
    paths = core.Paths(tmp / "ir", tmp / "cfg", tmp / "data")
    store = core.PresetStore(paths)
    mappings = [core.make_mapping([(1, 29, None), (1, 274, None)], "hold_keys(KEY_LEFTCTRL, KEY_C)", "keyboard"),
                core.make_mapping([(1, 275, None)], "toggle(key(BTN_LEFT).wait(50))", "mouse")]
    store.save("Demo Keyboard", "Default", mappings)
    state = gui.State(paths, paths.rules_file,
                      core.RemapperControl(runner=lambda cmd: (0, ""), binary="not-installed"))
    theme.apply_theme(app)
    window = gui.MainWindow(state)
    window.resize(980, 640)
    window.show()
    tab = window.mappings_tab
    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        app.processEvents()
        assert not window.grab().isNull()
    window.tabs.setCurrentIndex(0)
    app.processEvents()

    rows = [tab.devices.item(i).text() for i in range(tab.devices.count())]
    assert rows[0] == "With mappings" and "Available devices" in rows, rows
    assert tab.device() == "Demo Keyboard", tab.device()
    assert tab.devices.horizontalScrollBar().maximum() == 0, "device names are cut off"

    for column in (0, 1):
        index = tab.table.model().index(0, column)
        assert core.cap_names(index.data()), index.data()
    assert tab.table.columnWidth(0) >= 150, tab.table.columnWidth(0)
    assert tab.table.item(0, 0).toolTip() == "KEY_LEFTCTRL + BTN_MIDDLE"

    apply_button = window.findChild(gui.QPushButton, "primary")
    image = apply_button.grab().toImage()
    accent = app.palette().color(QPalette.ColorRole.Highlight)
    assert image.pixelColor(4, image.height() // 2).name() == accent.name(), "primary button is not filled"

    dialog = gui.MappingDialog(state, "Demo Keyboard", mappings[0], window)
    dialog.show()
    app.processEvents()
    assert dialog.input_label.text() == "Left Ctrl + Middle click", dialog.input_label.text()
    assert not dialog.grab().isNull()
    dialog.reject()

    store.file("Demo Keyboard", "Default").write_text("[{")
    gui.warn = lambda *args, **kwargs: None
    tab._preset_changed()
    app.processEvents()
    assert tab.restore.isVisible(), "no restore button for a damaged preset"
    state.switcher.stop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    if errors:
        sys.exit("errors inside Qt callbacks:\n" + "\n".join(errors))
    print("real window ok")
    sys.stdout.flush()
    os._exit(0)
