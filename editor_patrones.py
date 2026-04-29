from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime

from PySide6.QtCore import Qt, QRect, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QSpinBox,
    QLineEdit,
    QMessageBox,
    QColorDialog,
    QInputDialog,
    QFrame,
    QDoubleSpinBox,
)

from rgbmatrix import RGBMatrix, RGBMatrixOptions


Pixel = Tuple[int, int, Tuple[int, int, int]]
FrameData = List[Pixel]


@dataclass
class PlayRequest:
    frames: List[List[Pixel]]
    delay_ms: int = 300
    rows: int = 64
    cols: int = 64
    mode: str = "auto"   # "auto" o "manual"


def crear_matriz(rows: int = 64, cols: int = 64) -> RGBMatrix:
    options = RGBMatrixOptions()
    options.rows = rows
    options.cols = cols
    options.chain_length = 1
    options.parallel = 1
    options.hardware_mapping = "regular"
    options.disable_hardware_pulsing = True
    options.brightness = 100

    options.pwm_bits = 8
    options.pwm_dither_bits = 0
    options.pwm_lsb_nanoseconds = 110

    return RGBMatrix(options=options)


def _timestamp_name() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _save_reproduccion_log(base_dir: Path, payload: Dict[str, Any]) -> Path:
    out_dir = base_dir / "reproducciones"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = _timestamp_name() + ".json"
    path = out_dir / name
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    return path


def _orden_resumen(frames: List[List[Pixel]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, fr in enumerate(frames):
        out.append({"frame_index": i, "leds_encendidos": len(fr)})
    return out
    
def _orden_detallado(frames: List[List[Pixel]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, fr in enumerate(frames):
        coords = [[int(x), int(y)] for (x, y, _col) in fr]
        out.append({
            "frame_index": i,
            "leds_encendidos": len(coords),
            "coords": coords
        })
    return out


class LedCanvas(QWidget):
    pixelChanged = Signal(int, int, tuple)

    def __init__(self, w: int = 64, h: int = 64, zoom: int = 10) -> None:
        super().__init__()
        self.setMouseTracking(True)

        self.w = w
        self.h = h
        self.zoom = zoom

        self.color_actual = (255, 0, 0)
        self.mouse_down = False
        self.modo_borrado = False

        self._pixels: List[List[Tuple[int, int, int]]] = [
            [(0, 0, 0) for _ in range(self.h)] for _ in range(self.w)
        ]

        self._grid_pen = QPen(QColor(120, 120, 120))
        self._grid_pen.setWidth(1)

        self._border_pen = QPen(QColor(0, 0, 0))
        self._border_pen.setWidth(1)

        self.setFixedSize(self.w * self.zoom, self.h * self.zoom)

    def set_zoom(self, zoom: int) -> None:
        self.zoom = max(1, int(zoom))
        self.setFixedSize(self.w * self.zoom, self.h * self.zoom)
        self.update()

    def set_size(self, w: int, h: int) -> None:
        self.w = max(1, int(w))
        self.h = max(1, int(h))
        self._pixels = [[(0, 0, 0) for _ in range(self.h)] for _ in range(self.w)]
        self.setFixedSize(self.w * self.zoom, self.h * self.zoom)
        self.update()

    def clear(self) -> None:
        for x in range(self.w):
            for y in range(self.h):
                self._pixels[x][y] = (0, 0, 0)
        self.update()

    def get_pixel(self, x: int, y: int) -> Tuple[int, int, int]:
        return self._pixels[x][y]

    def set_pixel(self, x: int, y: int, col: Tuple[int, int, int], emit: bool = True) -> None:
        self._pixels[x][y] = col
        if emit:
            self.pixelChanged.emit(x, y, col)
        self.update(QRect(x * self.zoom, y * self.zoom, self.zoom, self.zoom))

    def to_frame_data(self) -> FrameData:
        datos: FrameData = []
        for x in range(self.w):
            for y in range(self.h):
                col = self._pixels[x][y]
                if col != (0, 0, 0):
                    datos.append((x, y, col))
        return datos

    def load_frame_data(self, datos: FrameData, emit: bool = False) -> None:
        self.clear()
        for x, y, col in datos:
            if 0 <= x < self.w and 0 <= y < self.h:
                self.set_pixel(x, y, col, emit=emit)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0))

        for x in range(self.w):
            for y in range(self.h):
                r, g, b = self._pixels[x][y]
                if (r, g, b) != (0, 0, 0):
                    painter.fillRect(
                        x * self.zoom,
                        y * self.zoom,
                        self.zoom,
                        self.zoom,
                        QColor(r, g, b),
                    )
                    painter.setPen(self._border_pen)
                    painter.drawRect(
                        x * self.zoom,
                        y * self.zoom,
                        self.zoom,
                        self.zoom,
                    )

        painter.setPen(self._grid_pen)
        for i in range(self.w + 1):
            x = i * self.zoom
            painter.drawLine(x, 0, x, self.h * self.zoom)
        for j in range(self.h + 1):
            y = j * self.zoom
            painter.drawLine(0, y, self.w * self.zoom, y)

    def _pos_to_cell(self, pos) -> Optional[Tuple[int, int]]:
        x = pos.x() // self.zoom
        y = pos.y() // self.zoom
        if 0 <= x < self.w and 0 <= y < self.h:
            return int(x), int(y)
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        self.mouse_down = True
        cell = self._pos_to_cell(event.position().toPoint() if hasattr(event, "position") else event.pos())
        if not cell:
            return
        x, y = cell
        self.modo_borrado = (self.get_pixel(x, y) != (0, 0, 0))
        self._apply_draw(x, y)

    def mouseMoveEvent(self, event) -> None:
        if not self.mouse_down:
            return
        cell = self._pos_to_cell(event.position().toPoint() if hasattr(event, "position") else event.pos())
        if not cell:
            return
        x, y = cell
        self._apply_draw(x, y)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.mouse_down = False

    def _apply_draw(self, x: int, y: int) -> None:
        if self.modo_borrado:
            self.set_pixel(x, y, (0, 0, 0), emit=True)
        else:
            self.set_pixel(x, y, self.color_actual, emit=True)


class EditorPatronesPage(QWidget):
    def __init__(
        self,
        playback,
        go_back_callback,
        base_dir: Path | None = None,
        hw_rows: int = 64,
        hw_cols: int = 64,
    ) -> None:
        super().__init__()

        self.playback = playback
        self.go_back_callback = go_back_callback

        self.hw_rows = hw_rows
        self.hw_cols = hw_cols

        self.BASE_DIR = base_dir or Path("/home/eysi/Programa")
        self.PATRONES_DIR = self.BASE_DIR / "patrones"
        self.PATRONES_DIR.mkdir(parents=True, exist_ok=True)

        self.matrix = crear_matriz(self.hw_rows, self.hw_cols)

        self.offset_x = 0
        self.offset_y = 0
        self.zoom = 10

        self.data_patrones: Dict[str, dict] = {}
        self._manual_active = False

        root = QHBoxLayout(self)

        left = QVBoxLayout()
        self.canvas = LedCanvas(w=64, h=64, zoom=self.zoom)
        self.canvas.pixelChanged.connect(self._on_pixel_changed)
        left.addWidget(self.canvas, alignment=Qt.AlignLeft | Qt.AlignTop)
        root.addLayout(left, 1)

        panel = QVBoxLayout()
        panel.setAlignment(Qt.AlignTop)

        title = QLabel("Editor de patrones")
        title.setStyleSheet("font-size: 18px;")
        panel.addWidget(title)

        self.lbl_color = QLabel("Color actual")
        self.lbl_color.setFrameStyle(QFrame.Panel | QFrame.Sunken)
        self._set_color_preview((255, 0, 0))
        panel.addWidget(self.lbl_color)

        btn_color = QPushButton("Seleccionar color")
        btn_color.clicked.connect(self._seleccionar_color)
        panel.addWidget(btn_color)

        panel.addWidget(self._hline())

        panel.addWidget(QLabel("Patron"))
        self.combo_patron = QComboBox()
        self.combo_patron.currentTextChanged.connect(self._on_patron_changed)
        panel.addWidget(self.combo_patron)

        btn_crear_patron = QPushButton("Crear nuevo patron")
        btn_crear_patron.clicked.connect(self._crear_patron)
        panel.addWidget(btn_crear_patron)

        panel.addWidget(self._hline())

        panel.addWidget(QLabel("Frames"))
        self.combo_frame = QComboBox()
        self.combo_frame.currentTextChanged.connect(self._on_frame_changed)
        panel.addWidget(self.combo_frame)

        btn_agregar_frame = QPushButton("Agregar nuevo frame")
        btn_agregar_frame.clicked.connect(self._guardar_frame)
        panel.addWidget(btn_agregar_frame)

        panel.addWidget(self._hline())

        row_speed = QHBoxLayout()
        row_speed.addWidget(QLabel("Velocidad (ms):"))
        self.spin_speed = QSpinBox()
        self.spin_speed.setRange(1, 2000)
        self.spin_speed.setValue(300)
        row_speed.addWidget(self.spin_speed)
        panel.addLayout(row_speed)

        # Configuracion experimento
        panel.addWidget(self._hline())
        cfg_title = QLabel("Configuracion experimento")
        cfg_title.setStyleSheet("font-size: 14px;")
        panel.addWidget(cfg_title)

        cfg1 = QHBoxLayout()
        cfg1.addWidget(QLabel("LEDs X:"))
        self.spin_ledx = QSpinBox()
        self.spin_ledx.setRange(1, 512)
        self.spin_ledx.setValue(self.canvas.w)
        cfg1.addWidget(self.spin_ledx)

        cfg1.addWidget(QLabel("LEDs Y:"))
        self.spin_ledy = QSpinBox()
        self.spin_ledy.setRange(1, 512)
        self.spin_ledy.setValue(self.canvas.h)
        cfg1.addWidget(self.spin_ledy)
        panel.addLayout(cfg1)

        cfg2 = QHBoxLayout()
        cfg2.addWidget(QLabel("Tamano matriz (m):"))
        self.spin_size_m = QDoubleSpinBox()
        self.spin_size_m.setDecimals(6)
        self.spin_size_m.setRange(0.0, 1000.0)
        self.spin_size_m.setValue(0.0)
        cfg2.addWidget(self.spin_size_m)

        cfg2.addWidget(QLabel("Distancia LED-muestra (m):"))
        self.spin_dist_m = QDoubleSpinBox()
        self.spin_dist_m.setDecimals(6)
        self.spin_dist_m.setRange(0.0, 1000.0)
        self.spin_dist_m.setValue(0.0)
        cfg2.addWidget(self.spin_dist_m)
        panel.addLayout(cfg2)

        cfg3 = QHBoxLayout()
        cfg3.addWidget(QLabel("Longitud de onda (nm):"))
        self.spin_lambda = QDoubleSpinBox()
        self.spin_lambda.setDecimals(3)
        self.spin_lambda.setRange(0.0, 5000.0)
        self.spin_lambda.setValue(0.0)
        cfg3.addWidget(self.spin_lambda)
        panel.addLayout(cfg3)

        panel.addWidget(self._hline())

        row_play = QHBoxLayout()

        btn_play = QPushButton("Reproducir")
        btn_play.clicked.connect(self._reproducir_auto)
        row_play.addWidget(btn_play)

        btn_play_manual = QPushButton("Reproduccion manual")
        btn_play_manual.clicked.connect(self._reproducir_manual)
        row_play.addWidget(btn_play_manual)

        self.btn_next = QPushButton("Siguiente frame")
        self.btn_next.clicked.connect(self._next_step)
        self.btn_next.setEnabled(False)
        row_play.addWidget(self.btn_next)

        panel.addLayout(row_play)

        btn_cancel = QPushButton("Cancelar reproduccion")
        btn_cancel.clicked.connect(self.playback.stop)
        panel.addWidget(btn_cancel)

        btn_limpiar = QPushButton("Limpiar")
        btn_limpiar.clicked.connect(self._limpiar)
        panel.addWidget(btn_limpiar)

        panel.addWidget(self._hline())

        panel.addWidget(QLabel("Dimensiones y offset"))
        self.edit_w = QLineEdit("64")
        self.edit_h = QLineEdit("64")
        self.edit_offx = QLineEdit("0")
        self.edit_offy = QLineEdit("0")
        self.spin_zoom = QSpinBox()
        self.spin_zoom.setRange(1, 40)
        self.spin_zoom.setValue(self.zoom)

        panel.addWidget(QLabel("Ancho (celdas)"))
        panel.addWidget(self.edit_w)
        panel.addWidget(QLabel("Alto (celdas)"))
        panel.addWidget(self.edit_h)

        panel.addWidget(QLabel("Offset X (hardware)"))
        panel.addWidget(self.edit_offx)
        panel.addWidget(QLabel("Offset Y (hardware)"))
        panel.addWidget(self.edit_offy)

        row_zoom = QHBoxLayout()
        row_zoom.addWidget(QLabel("Zoom"))
        row_zoom.addWidget(self.spin_zoom)
        panel.addLayout(row_zoom)

        btn_apply = QPushButton("Aplicar cambios")
        btn_apply.clicked.connect(self._aplicar_cambios)
        panel.addWidget(btn_apply)

        panel.addWidget(self._hline())

        btn_back = QPushButton("Volver al menu")
        btn_back.clicked.connect(self._volver_menu)
        panel.addWidget(btn_back)

        panel.addStretch(1)
        root.addLayout(panel, 0)

        self.playback.playing_changed.connect(self._on_playing_changed)
        self._on_playing_changed(self.playback.is_playing())

        self._cargar_lista_patrones()

    def _hline(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        return line

    @Slot(bool)
    def _on_playing_changed(self, playing: bool) -> None:
        if not playing:
            self._manual_active = False
        self.btn_next.setEnabled(playing and self._manual_active)

    def _info(self, msg: str) -> None:
        QMessageBox.information(self, "Info", msg)

    def _error(self, msg: str) -> None:
        QMessageBox.critical(self, "Error", msg)

    def _set_color_preview(self, rgb: Tuple[int, int, int]) -> None:
        r, g, b = rgb
        self.lbl_color.setStyleSheet(f"background-color: rgb({r},{g},{b}); padding: 8px;")

    @Slot()
    def _seleccionar_color(self) -> None:
        col = QColorDialog.getColor(QColor(*self.canvas.color_actual), self, "Elige un color")
        if not col.isValid():
            return
        rgb = (col.red(), col.green(), col.blue())
        self.canvas.color_actual = rgb
        self._set_color_preview(rgb)

    @Slot(int, int, tuple)
    def _on_pixel_changed(self, x: int, y: int, col: tuple) -> None:
        hx = x + self.offset_x
        hy = y + self.offset_y
        if 0 <= hx < self.hw_cols and 0 <= hy < self.hw_rows:
            r, g, b = col
            self.matrix.SetPixel(hx, hy, int(r), int(g), int(b))

    def _limpiar_hardware_total(self) -> None:
        self.matrix.Clear()

    @Slot()
    def _limpiar(self) -> None:
        self.canvas.clear()
        self._limpiar_hardware_total()

    @Slot()
    def _aplicar_cambios(self) -> None:
        try:
            w = int(self.edit_w.text().strip())
            h = int(self.edit_h.text().strip())
            offx = int(self.edit_offx.text().strip())
            offy = int(self.edit_offy.text().strip())
            zoom = int(self.spin_zoom.value())
        except ValueError:
            self._error("Dimensiones y offset deben ser enteros validos.")
            return

        self.offset_x = offx
        self.offset_y = offy
        self.zoom = zoom

        self.canvas.set_size(w, h)
        self.canvas.set_zoom(zoom)

        # Mantener LEDs X/Y en sync con el area de dibujo por defecto
        self.spin_ledx.setValue(self.canvas.w)
        self.spin_ledy.setValue(self.canvas.h)

        self._limpiar_hardware_total()

    def _guardar_patron_json(self, nombre: str) -> None:
        path = self.PATRONES_DIR / f"{nombre}.json"
        with open(path, "w") as f:
            json.dump(self.data_patrones[nombre], f, indent=2)

    def _cargar_patron_json(self, nombre: str) -> None:
        path = self.PATRONES_DIR / f"{nombre}.json"
        with open(path, "r") as f:
            self.data_patrones[nombre] = json.load(f)

    def _listar_jsons(self) -> List[Path]:
        return sorted(self.PATRONES_DIR.glob("*.json"))

    def _cargar_lista_patrones(self) -> None:
        self.combo_patron.blockSignals(True)
        self.combo_patron.clear()

        files = self._listar_jsons()
        if not files:
            self.combo_patron.blockSignals(False)
            self.combo_frame.clear()
            return

        for p in files:
            self.combo_patron.addItem(p.stem)

        self.combo_patron.setCurrentIndex(0)
        self.combo_patron.blockSignals(False)
        self._on_patron_changed(self.combo_patron.currentText())

    @Slot()
    def _crear_patron(self) -> None:
        nombre, ok = QInputDialog.getText(self, "Nuevo patron", "Nombre del nuevo patron:")
        if not ok:
            return
        nombre = (nombre or "").strip()
        if not nombre:
            return

        self.data_patrones[nombre] = {"nombre": nombre, "frames": []}
        self._guardar_patron_json(nombre)
        self._cargar_lista_patrones()

        idx = self.combo_patron.findText(nombre)
        if idx >= 0:
            self.combo_patron.setCurrentIndex(idx)

    @Slot(str)
    def _on_patron_changed(self, nombre: str) -> None:
        nombre = (nombre or "").strip()
        if not nombre:
            self.combo_frame.clear()
            return

        try:
            self._cargar_patron_json(nombre)
        except Exception as e:
            self._error(f"No se pudo cargar el patron '{nombre}': {e}")
            return

        self._cargar_lista_frames(nombre)

    def _cargar_lista_frames(self, patron_nombre: str) -> None:
        self.combo_frame.blockSignals(True)
        self.combo_frame.clear()

        frs = self.data_patrones.get(patron_nombre, {}).get("frames", [])
        for fr in frs:
            nm = fr.get("nombre", "")
            if nm:
                self.combo_frame.addItem(nm)

        self.combo_frame.blockSignals(False)

        if self.combo_frame.count() > 0:
            self.combo_frame.setCurrentIndex(0)
            self._on_frame_changed(self.combo_frame.currentText())
        else:
            self._limpiar()

    @Slot()
    def _guardar_frame(self) -> None:
        patron = (self.combo_patron.currentText() or "").strip()
        if not patron:
            self._info("Selecciona un patron primero.")
            return

        nombre_frame, ok = QInputDialog.getText(self, "Nuevo frame", "Nombre del frame:")
        if not ok:
            return
        nombre_frame = (nombre_frame or "").strip()
        if not nombre_frame:
            return

        datos = []
        for x, y, col in self.canvas.to_frame_data():
            r, g, b = col
            datos.append([x, y, [int(r), int(g), int(b)]])

        nuevo = {"nombre": nombre_frame, "datos": datos}
        self.data_patrones[patron]["frames"].append(nuevo)
        self._guardar_patron_json(patron)
        self._cargar_lista_frames(patron)

        idx = self.combo_frame.findText(nombre_frame)
        if idx >= 0:
            self.combo_frame.setCurrentIndex(idx)

    @Slot(str)
    def _on_frame_changed(self, frame_nombre: str) -> None:
        patron = (self.combo_patron.currentText() or "").strip()
        frame_nombre = (frame_nombre or "").strip()
        if not patron or not frame_nombre:
            return

        frs = self.data_patrones.get(patron, {}).get("frames", [])
        target = None
        for fr in frs:
            if fr.get("nombre") == frame_nombre:
                target = fr
                break
        if not target:
            return

        self.canvas.load_frame_data(self._datos_to_frame(target.get("datos", [])), emit=False)
        self._limpiar_hardware_total()
        self._pintar_hardware_desde_canvas()

    def _pintar_hardware_desde_canvas(self) -> None:
        for x in range(self.canvas.w):
            for y in range(self.canvas.h):
                col = self.canvas.get_pixel(x, y)
                hx = x + self.offset_x
                hy = y + self.offset_y
                if 0 <= hx < self.hw_cols and 0 <= hy < self.hw_rows:
                    r, g, b = col
                    self.matrix.SetPixel(hx, hy, int(r), int(g), int(b))

    def _datos_to_frame(self, datos_json) -> FrameData:
        out: FrameData = []
        for item in datos_json:
            x, y, col = item
            r, g, b = col
            out.append((int(x), int(y), (int(r), int(g), int(b))))
        return out

    def _build_play_frames(self) -> Optional[List[List[Pixel]]]:
        patron = (self.combo_patron.currentText() or "").strip()
        if not patron:
            self._info("Selecciona un patron primero.")
            return None

        frs = self.data_patrones.get(patron, {}).get("frames", [])
        if not frs:
            self._info("El patron no tiene frames.")
            return None

        frames: List[List[Pixel]] = []
        for fr in frs:
            datos = fr.get("datos", [])
            pix: List[Pixel] = []
            for x, y, col in datos:
                r, g, b = col
                hx = int(x) + self.offset_x
                hy = int(y) + self.offset_y
                pix.append((hx, hy, (int(r), int(g), int(b))))
            frames.append(pix)
        return frames

    def _build_log_payload(self, patron_nombre: str, frames: List[List[Pixel]], mode: str) -> Dict[str, Any]:
        leds_x = int(self.spin_ledx.value())
        leds_y = int(self.spin_ledy.value())
        size_m = float(self.spin_size_m.value())
        dist_m = float(self.spin_dist_m.value())
        lambda_nm = float(self.spin_lambda.value())
        vel_ms = int(self.spin_speed.value())

        payload: Dict[str, Any] = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "patron": patron_nombre,
            "leds_x": leds_x,
            "leds_y": leds_y,
            "tamano_matriz_m": size_m,
            "distancia_led_muestra_m": dist_m,
            "longitud_onda_nm": lambda_nm,
            "modo": mode,
            "velocidad_ms": vel_ms if mode == "auto" else None,
            "orden_encendido": _orden_detallado(frames),
            "frames_total": len(frames),
            "offset_x": int(self.offset_x),
            "offset_y": int(self.offset_y),
            "area_dibujo_x": int(self.canvas.w),
            "area_dibujo_y": int(self.canvas.h),
        }
        return payload

    @Slot()
    def _reproducir_auto(self) -> None:
        if self.playback.is_playing():
            self._info("Ya hay una reproduccion en curso. Cancelala primero.")
            return

        patron = (self.combo_patron.currentText() or "").strip()
        frames = self._build_play_frames()
        if not frames:
            return

        payload = self._build_log_payload(patron, frames, "auto")
        path = _save_reproduccion_log(self.BASE_DIR, payload)

        self._manual_active = False
        req = PlayRequest(
            frames=frames,
            delay_ms=int(self.spin_speed.value()),
            rows=self.hw_rows,
            cols=self.hw_cols,
            mode="auto",
        )
        self.playback.play(req)
        self._info(f"Registro guardado en: {path}")

    @Slot()
    def _reproducir_manual(self) -> None:
        if self.playback.is_playing():
            self._info("Ya hay una reproduccion en curso. Cancelala primero.")
            return

        patron = (self.combo_patron.currentText() or "").strip()
        frames = self._build_play_frames()
        if not frames:
            return

        payload = self._build_log_payload(patron, frames, "manual")
        path = _save_reproduccion_log(self.BASE_DIR, payload)

        self._manual_active = True
        req = PlayRequest(
            frames=frames,
            delay_ms=int(self.spin_speed.value()),
            rows=self.hw_rows,
            cols=self.hw_cols,
            mode="manual",
        )
        self.playback.play(req)
        self.btn_next.setEnabled(True)
        self._info(f"Registro guardado en: {path}")

    @Slot()
    def _next_step(self) -> None:
        self.playback.next_step()

    @Slot()
    def _volver_menu(self) -> None:
        if self.playback.is_playing():
            self.playback.stop()
        self._limpiar_hardware_total()
        self.go_back_callback()
