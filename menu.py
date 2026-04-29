import sys
import time
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple, Optional

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QStackedWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QMessageBox,
)

from rgbmatrix import RGBMatrix, RGBMatrixOptions

from patrones_guardados import PatronesGuardadosPage
from patrones_predeterminados import PatronesPredeterminadosPage
from editor_patrones import EditorPatronesPage


def crear_matriz(rows: int = 64, cols: int = 64) -> RGBMatrix:
    opts = RGBMatrixOptions()
    opts.rows = rows
    opts.cols = cols
    opts.chain_length = 1
    opts.parallel = 1
    opts.hardware_mapping = "regular"
    opts.disable_hardware_pulsing = True
    opts.brightness = 100
    return RGBMatrix(options=opts)


Pixel = Tuple[int, int, Tuple[int, int, int]]
Frame = List[Pixel]


@dataclass
class PlayRequest:
    frames: List[Frame]
    delay_ms: int = 300
    rows: int = 64
    cols: int = 64
    mode: str = "auto"   # "auto" o "manual"


class MatrixPlayerWorker(QObject):
    finished = Signal(str)
    error = Signal(str)
    started = Signal()
    stopped = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._stop_requested = False
        self._matrix: Optional[RGBMatrix] = None
        self._next_event = threading.Event()

    @Slot()
    def stop(self) -> None:
        self._stop_requested = True
        self._next_event.set()
        try:
            if self._matrix is not None:
                self._matrix.Clear()
        except Exception:
            pass

    @Slot()
    def next_step(self) -> None:
        self._next_event.set()

    @Slot(object)
    def play(self, req: PlayRequest) -> None:
        self._stop_requested = False
        self._next_event.clear()
        self.started.emit()

        try:
            self._matrix = crear_matriz(req.rows, req.cols)

            for frame in req.frames:
                if self._stop_requested:
                    self._matrix.Clear()
                    self.stopped.emit()
                    self.finished.emit("Reproduccion cancelada.")
                    return

                self._matrix.Clear()
                for x, y, col in frame:
                    r, g, b = col
                    self._matrix.SetPixel(x, y, r, g, b)

                if req.mode == "manual":
                    self._next_event.clear()
                    while not self._stop_requested:
                        if self._next_event.wait(timeout=0.05):
                            break
                else:
                    time.sleep(max(1, req.delay_ms) / 1000.0)

            self._matrix.Clear()
            self.finished.emit("Reproduccion completada.")
        except Exception as e:
            self.error.emit(f"Error en reproduccion: {e}")
        finally:
            self._matrix = None


class PlaybackController(QObject):
    playing_changed = Signal(bool)
    info = Signal(str)
    error = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._thread = QThread()
        self._worker = MatrixPlayerWorker()
        self._worker.moveToThread(self._thread)
        self._thread.start()

        self._is_playing = False
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)

    def is_playing(self) -> bool:
        return self._is_playing

    @Slot()
    def stop(self) -> None:
        if not self._is_playing:
            return
        self._worker.stop()

    @Slot()
    def next_step(self) -> None:
        self._worker.next_step()

    def play(self, req: PlayRequest) -> None:
        if self._is_playing:
            self.info.emit("Ya hay una reproduccion en curso. Cancelala primero.")
            return

        self._is_playing = True
        self.playing_changed.emit(True)

        from PySide6.QtCore import Signal

        class _Invoker(QObject):
            go = Signal(object)

        inv = _Invoker()
        inv.moveToThread(self._thread)
        inv.go.connect(self._worker.play)
        inv.go.emit(req)
        inv.deleteLater()

    @Slot(str)
    def _on_finished(self, msg: str) -> None:
        self._is_playing = False
        self.playing_changed.emit(False)
        self.info.emit(msg)

    @Slot(str)
    def _on_error(self, msg: str) -> None:
        self._is_playing = False
        self.playing_changed.emit(False)
        self.error.emit(msg)

    def shutdown(self) -> None:
        try:
            self.stop()
        except Exception:
            pass
        self._thread.quit()
        self._thread.wait(1500)


class MenuPage(QWidget):
    def __init__(self, goto_predef, goto_guardados, goto_editor) -> None:
        super().__init__()
        layout = QVBoxLayout(self)

        title = QLabel("Control de matriz")
        title.setStyleSheet("font-size: 24px;")
        layout.addWidget(title)

        btn_predef = QPushButton("PATRONES PREDEFINIDOS")
        btn_predef.setMinimumHeight(50)
        btn_predef.clicked.connect(goto_predef)
        layout.addWidget(btn_predef)

        btn_guard = QPushButton("PATRONES GUARDADOS")
        btn_guard.setMinimumHeight(50)
        btn_guard.clicked.connect(goto_guardados)
        layout.addWidget(btn_guard)

        btn_editor = QPushButton("EDITOR DE PATRONES")
        btn_editor.setMinimumHeight(50)
        btn_editor.clicked.connect(goto_editor)
        layout.addWidget(btn_editor)

        btn_sim = QPushButton("SIMULACION (no implementado)")
        btn_sim.setMinimumHeight(50)
        btn_sim.clicked.connect(
            lambda: QMessageBox.information(
                self,
                "Opcion no disponible",
                "La opcion 'SIMULACION' aun no esta implementada.",
            )
        )
        layout.addWidget(btn_sim)

        layout.addStretch(1)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Control de matriz")
        self.resize(1200, 800)

        self.playback = PlaybackController()
        self.playback.info.connect(self._show_info)
        self.playback.error.connect(self._show_error)

        top = QWidget()
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(8, 8, 8, 8)

        self.btn_cancel = QPushButton("Cancelar reproduccion")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.playback.stop)
        top_layout.addWidget(self.btn_cancel)

        self.btn_home = QPushButton("Menu")
        self.btn_home.clicked.connect(self._goto_menu)
        top_layout.addWidget(self.btn_home)

        top_layout.addStretch(1)

        self.stack = QStackedWidget()

        self.page_menu = MenuPage(
            goto_predef=self._goto_predef,
            goto_guardados=self._goto_guardados,
            goto_editor=self._goto_editor,
        )

        self.page_predef = PatronesPredeterminadosPage(
            playback=self.playback,
            go_back_callback=self._goto_menu,
            rows=64,
            cols=64,
        )

        self.page_guardados = PatronesGuardadosPage(
            playback=self.playback,
            go_back_callback=self._goto_menu,
            dir_patrones=Path("/home/eysi/Programa/patrones"),
            base_dir=Path("/home/eysi/Programa"),
            rows=64,
            cols=64,
        )

        self.page_editor = EditorPatronesPage(
            playback=self.playback,
            go_back_callback=self._goto_menu,
            base_dir=Path("/home/eysi/Programa"),
            hw_rows=64,
            hw_cols=64,
        )

        self.stack.addWidget(self.page_menu)
        self.stack.addWidget(self.page_predef)
        self.stack.addWidget(self.page_guardados)
        self.stack.addWidget(self.page_editor)

        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.addWidget(top)
        central_layout.addWidget(self.stack)
        self.setCentralWidget(central)

        self.playback.playing_changed.connect(self._on_playing_changed)

    @Slot(bool)
    def _on_playing_changed(self, playing: bool) -> None:
        self.btn_cancel.setEnabled(playing)

    def _goto_menu(self) -> None:
        self.stack.setCurrentWidget(self.page_menu)

    def _goto_predef(self) -> None:
        self.stack.setCurrentWidget(self.page_predef)

    def _goto_guardados(self) -> None:
        self.stack.setCurrentWidget(self.page_guardados)

    def _goto_editor(self) -> None:
        self.stack.setCurrentWidget(self.page_editor)

    @Slot(str)
    def _show_info(self, msg: str) -> None:
        QMessageBox.information(self, "Info", msg)

    @Slot(str)
    def _show_error(self, msg: str) -> None:
        QMessageBox.critical(self, "Error", msg)

    def closeEvent(self, event) -> None:
        self.playback.shutdown()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())