from __future__ import annotations

import json
import random
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from typing import List, Tuple, Callable, Optional, Dict, Any
from datetime import datetime

from PySide6.QtCore import Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QSpinBox,
    QMessageBox,
    QColorDialog,
    QFrame,
    QInputDialog,
    QDoubleSpinBox,
)

Pixel = Tuple[int, int, Tuple[int, int, int]]
Frame = List[Pixel]


@dataclass
class PlayRequest:
    frames: List[Frame]
    delay_ms: int = 300
    rows: int = 64
    cols: int = 64
    mode: str = "auto"   # "auto" o "manual"


BASE_DIR = Path("/home/eysi/Programa")
PATRONES_DIR = BASE_DIR / "patrones"
PATRONES_DIR.mkdir(parents=True, exist_ok=True)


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


def _orden_resumen(frames: List[Frame]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, fr in enumerate(frames):
        out.append({"frame_index": i, "leds_encendidos": len(fr)})
    return out

def _orden_detallado(frames: List[Frame]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, fr in enumerate(frames):
        coords = [[int(x), int(y)] for (x, y, _col) in fr]
        out.append({
            "frame_index": i,
            "leds_encendidos": len(coords),
            "coords": coords
        })
    return out
    
    
def frames_squares(width: int, height: int, n: int) -> List[List[Tuple[int, int]]]:
    bw = width // n
    bh = height // n
    frames: List[List[Tuple[int, int]]] = []
    for i in range(n):
        for j in range(n):
            xs = range(i * bw, width if i == n - 1 else (i + 1) * bw)
            ys = range(j * bh, height if j == n - 1 else (j + 1) * bh)
            frames.append([(x, y) for x in xs for y in ys])
    return frames


def frames_cartesiano(width: int, height: int) -> List[List[Tuple[int, int]]]:
    return [[(x, y)] for y in range(height) for x in range(width)]


def frames_espiral(width: int, height: int, outward: bool = True) -> List[List[Tuple[int, int]]]:
    cx, cy = width // 2, height // 2
    x, y = cx, cy
    dx, dy = 1, 0
    steps = 1
    path = [(x, y)]
    while len(path) < width * height:
        for _ in range(2):
            for _ in range(steps):
                x += dx
                y += dy
                if 0 <= x < width and 0 <= y < height:
                    path.append((x, y))
            dx, dy = -dy, dx
        steps += 1
    if not outward:
        path.reverse()
    return [[pos] for pos in path]


def frames_rings(width: int, height: int) -> List[List[Tuple[int, int]]]:
    cx, cy = width / 2, height / 2
    dist_map: dict[int, List[Tuple[int, int]]] = {}
    for x in range(width):
        for y in range(height):
            r = int(sqrt((x - cx) ** 2 + (y - cy) ** 2))
            dist_map.setdefault(r, []).append((x, y))
    return [dist_map[r] for r in sorted(dist_map)]


def frames_random(width: int, height: int) -> List[List[Tuple[int, int]]]:
    coords = [(x, y) for x in range(width) for y in range(height)]
    random.shuffle(coords)
    return [[pos] for pos in coords]


def frames_brightfield(width: int, height: int) -> List[List[Tuple[int, int]]]:
    cx, cy = width / 2, height / 2
    thresh = min(width, height) / 4
    pts = [
        (x, y)
        for x in range(width)
        for y in range(height)
        if sqrt((x - cx) ** 2 + (y - cy) ** 2) <= thresh
    ]
    return [pts]


def frames_darkfield(width: int, height: int) -> List[List[Tuple[int, int]]]:
    cx, cy = width / 2, height / 2
    thresh = min(width, height) / 4
    pts = [
        (x, y)
        for x in range(width)
        for y in range(height)
        if sqrt((x - cx) ** 2 + (y - cy) ** 2) > thresh
    ]
    return [pts]


def frames_cruz(width: int, height: int) -> List[List[Tuple[int, int]]]:
    mx, my = width // 2, height // 2
    pts = [(x, my) for x in range(width)] + [(mx, y) for y in range(height)]
    return [pts]


def get_pattern_func(name: str) -> Optional[Callable[[int, int], List[List[Tuple[int, int]]]]]:
    return {
        "Cartesiano": frames_cartesiano,
        "Espiral ext.": lambda w, h: frames_espiral(w, h, True),
        "Espiral int.": lambda w, h: frames_espiral(w, h, False),
        "Anillos": frames_rings,
        "Brightfield": frames_brightfield,
        "Darkfield": frames_darkfield,
        "Cruz": frames_cruz,
    }.get(name)


pattern_options = [
    "Cartesiano",
    "Espiral ext.",
    "Espiral int.",
    "Anillos",
    "Sectores",
    "Aleatorio",
    "Brightfield",
    "Darkfield",
    "Cruz",
    "Multi-LED",
]


def guardar_json(nombre: str, frames_xy: List[List[Tuple[int, int]]], color: Tuple[int, int, int]) -> Path:
    data = {"nombre": nombre, "frames": []}
    for i, fr in enumerate(frames_xy):
        datos = [[x, y, [int(color[0]), int(color[1]), int(color[2])]] for x, y in fr]
        data["frames"].append({"nombre": f"frame_{i}", "datos": datos})
    path = PATRONES_DIR / f"{nombre}.json"
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    return path


class PatronesPredeterminadosPage(QWidget):
    def __init__(
        self,
        playback,
        go_back_callback,
        rows: int = 64,
        cols: int = 64,
    ) -> None:
        super().__init__()

        self.playback = playback
        self.go_back_callback = go_back_callback
        self.rows = rows
        self.cols = cols

        self.color = (255, 255, 255)
        self._last_frames_xy: List[List[Tuple[int, int]]] = []
        self._manual_active = False

        root = QVBoxLayout(self)

        title = QLabel("Patrones predeterminados")
        title.setStyleSheet("font-size: 18px;")
        root.addWidget(title)

        row_pat = QHBoxLayout()
        row_pat.addWidget(QLabel("Patron:"))
        self.combo_pat = QComboBox()
        self.combo_pat.addItems(pattern_options)
        self.combo_pat.currentTextChanged.connect(self._on_pat_changed)
        row_pat.addWidget(self.combo_pat, 1)
        root.addLayout(row_pat)

        row_wh = QHBoxLayout()
        row_wh.addWidget(QLabel("Ancho:"))
        self.spin_w = QSpinBox()
        self.spin_w.setRange(1, 256)
        self.spin_w.setValue(self.cols)
        row_wh.addWidget(self.spin_w)

        row_wh.addWidget(QLabel("Alto:"))
        self.spin_h = QSpinBox()
        self.spin_h.setRange(1, 256)
        self.spin_h.setValue(self.rows)
        row_wh.addWidget(self.spin_h)
        row_wh.addStretch(1)
        root.addLayout(row_wh)

        root.addWidget(self._hline())

        row_area1 = QHBoxLayout()
        row_area1.addWidget(QLabel("x0"))
        self.spin_x0 = QSpinBox()
        self.spin_x0.setRange(0, 255)
        self.spin_x0.setValue(0)
        row_area1.addWidget(self.spin_x0)

        row_area1.addWidget(QLabel("y0"))
        self.spin_y0 = QSpinBox()
        self.spin_y0.setRange(0, 255)
        self.spin_y0.setValue(0)
        row_area1.addWidget(self.spin_y0)
        row_area1.addStretch(1)
        root.addLayout(row_area1)

        row_area2 = QHBoxLayout()
        row_area2.addWidget(QLabel("x1"))
        self.spin_x1 = QSpinBox()
        self.spin_x1.setRange(0, 255)
        self.spin_x1.setValue(self.cols - 1)
        row_area2.addWidget(self.spin_x1)

        row_area2.addWidget(QLabel("y1"))
        self.spin_y1 = QSpinBox()
        self.spin_y1.setRange(0, 255)
        self.spin_y1.setValue(self.rows - 1)
        row_area2.addWidget(self.spin_y1)
        row_area2.addStretch(1)
        root.addLayout(row_area2)

        root.addWidget(self._hline())

        row_cv = QHBoxLayout()
        self.lbl_color = QLabel("Color")
        self.lbl_color.setFrameStyle(QFrame.Panel | QFrame.Sunken)
        self._set_color_preview(self.color)
        row_cv.addWidget(self.lbl_color, 1)

        btn_color = QPushButton("Seleccionar color")
        btn_color.clicked.connect(self._select_color)
        row_cv.addWidget(btn_color)

        row_cv.addWidget(QLabel("Vel (ms):"))
        self.spin_speed = QSpinBox()
        self.spin_speed.setRange(1, 2000)
        self.spin_speed.setValue(10)
        row_cv.addWidget(self.spin_speed)
        row_cv.addStretch(1)
        root.addLayout(row_cv)

        root.addWidget(self._hline())

        self.row_extra = QHBoxLayout()
        self.lbl_extra = QLabel("")
        self.spin_extra = QSpinBox()
        self.spin_extra.setRange(1, 4096)
        self.spin_extra.setValue(4)
        self.row_extra.addWidget(self.lbl_extra)
        self.row_extra.addWidget(self.spin_extra)
        self.row_extra.addStretch(1)
        root.addLayout(self.row_extra)

        # Configuracion experimento
        root.addWidget(self._hline())
        cfg_title = QLabel("Configuracion experimento")
        cfg_title.setStyleSheet("font-size: 14px;")
        root.addWidget(cfg_title)

        cfg1 = QHBoxLayout()
        cfg1.addWidget(QLabel("LEDs X:"))
        self.spin_ledx = QSpinBox()
        self.spin_ledx.setRange(1, 512)
        self.spin_ledx.setValue(self.cols)
        cfg1.addWidget(self.spin_ledx)

        cfg1.addWidget(QLabel("LEDs Y:"))
        self.spin_ledy = QSpinBox()
        self.spin_ledy.setRange(1, 512)
        self.spin_ledy.setValue(self.rows)
        cfg1.addWidget(self.spin_ledy)
        cfg1.addStretch(1)
        root.addLayout(cfg1)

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
        cfg2.addStretch(1)
        root.addLayout(cfg2)

        cfg3 = QHBoxLayout()
        cfg3.addWidget(QLabel("Longitud de onda (nm):"))
        self.spin_lambda = QDoubleSpinBox()
        self.spin_lambda.setDecimals(3)
        self.spin_lambda.setRange(0.0, 5000.0)
        self.spin_lambda.setValue(0.0)
        cfg3.addWidget(self.spin_lambda)
        cfg3.addStretch(1)
        root.addLayout(cfg3)

        root.addWidget(self._hline())

        row_btn = QHBoxLayout()

        self.btn_repro = QPushButton("Reproducir")
        self.btn_repro.clicked.connect(self._reproducir_auto)
        row_btn.addWidget(self.btn_repro)

        self.btn_repro_manual = QPushButton("Reproduccion manual")
        self.btn_repro_manual.clicked.connect(self._reproducir_manual)
        row_btn.addWidget(self.btn_repro_manual)

        self.btn_next = QPushButton("Siguiente frame")
        self.btn_next.clicked.connect(self._next_step)
        self.btn_next.setEnabled(False)
        row_btn.addWidget(self.btn_next)

        self.btn_cancel = QPushButton("Cancelar reproduccion")
        self.btn_cancel.clicked.connect(self.playback.stop)
        row_btn.addWidget(self.btn_cancel)

        self.btn_guardar = QPushButton("Guardar JSON (patron)")
        self.btn_guardar.clicked.connect(self._guardar_json)
        row_btn.addWidget(self.btn_guardar)

        self.btn_back = QPushButton("Volver al menu")
        self.btn_back.clicked.connect(self._back)
        row_btn.addWidget(self.btn_back)

        row_btn.addStretch(1)
        root.addLayout(row_btn)

        root.addStretch(1)

        self.playback.playing_changed.connect(self._on_playing_changed)
        self._on_playing_changed(self.playback.is_playing())

        self._on_pat_changed(self.combo_pat.currentText())

    def _hline(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        return line

    def _set_color_preview(self, rgb: Tuple[int, int, int]) -> None:
        r, g, b = rgb
        self.lbl_color.setStyleSheet(f"background-color: rgb({r},{g},{b}); padding: 8px;")

    @Slot()
    def _select_color(self) -> None:
        col = QColorDialog.getColor(QColor(*self.color), self, "Elige un color")
        if not col.isValid():
            return
        self.color = (col.red(), col.green(), col.blue())
        self._set_color_preview(self.color)

    @Slot(bool)
    def _on_playing_changed(self, playing: bool) -> None:
        self.btn_repro.setEnabled(not playing)
        self.btn_repro_manual.setEnabled(not playing)
        self.btn_guardar.setEnabled(not playing)
        self.btn_cancel.setEnabled(playing)

        if not playing:
            self._manual_active = False
        self.btn_next.setEnabled(playing and self._manual_active)

    def _info(self, msg: str) -> None:
        QMessageBox.information(self, "Info", msg)

    @Slot(str)
    def _on_pat_changed(self, patron: str) -> None:
        patron = patron or ""
        if patron == "Sectores":
            self.lbl_extra.setText("# Sectores:")
            self.spin_extra.setRange(1, 256)
            self.spin_extra.setValue(4)
            self._show_extra(True)
        elif patron == "Aleatorio":
            self.lbl_extra.setText("# Frames:")
            self.spin_extra.setRange(1, 65535)
            self.spin_extra.setValue(10)
            self._show_extra(True)
        elif patron == "Multi-LED":
            self.lbl_extra.setText("# LEDs por frame:")
            self.spin_extra.setRange(1, 65535)
            self.spin_extra.setValue(5)
            self._show_extra(True)
        else:
            self._show_extra(False)

    def _show_extra(self, show: bool) -> None:
        self.lbl_extra.setVisible(show)
        self.spin_extra.setVisible(show)

    def _calc_area(self) -> Tuple[int, int, int, int, int, int]:
        w = int(self.spin_w.value())
        h = int(self.spin_h.value())

        x0 = max(0, min(int(self.spin_x0.value()), w - 1))
        x1 = max(0, min(int(self.spin_x1.value()), w - 1))
        y0 = max(0, min(int(self.spin_y0.value()), h - 1))
        y1 = max(0, min(int(self.spin_y1.value()), h - 1))

        if x0 > x1:
            x0, x1 = x1, x0
        if y0 > y1:
            y0, y1 = y1, y0

        return w, h, x0, y0, x1, y1

    def _generar_frames_xy(self) -> List[List[Tuple[int, int]]]:
        w, h, x0, y0, x1, y1 = self._calc_area()
        patron = self.combo_pat.currentText()

        ww = x1 - x0 + 1
        hh = y1 - y0 + 1

        if patron == "Sectores":
            total = int(self.spin_extra.value())
            grid_n = int(sqrt(total))
            if grid_n * grid_n != total:
                self._info("Numero de sectores debe ser cuadrado perfecto.")
            return frames_squares(ww, hh, max(1, grid_n))

        if patron == "Aleatorio":
            allf = frames_random(ww, hh)
            count = min(int(self.spin_extra.value()), len(allf))
            return allf[:count]

        if patron in ("Brightfield", "Darkfield", "Cruz"):
            func = get_pattern_func(patron)
            if not func:
                return []
            pts = func(ww, hh)[0]
            return [[pt] for pt in pts]

        if patron == "Multi-LED":
            size = max(1, int(self.spin_extra.value()))
            coords = [(x, y) for x in range(ww) for y in range(hh)]
            return [coords[i : i + size] for i in range(0, len(coords), size)]

        func = get_pattern_func(patron)
        if not func:
            return []
        return func(ww, hh)

    def _to_play_frames(self, frames_xy: List[List[Tuple[int, int]]]) -> List[Frame]:
        w, h, x0, y0, x1, y1 = self._calc_area()
        out: List[Frame] = []
        for fr in frames_xy:
            pix: Frame = []
            for dx, dy in fr:
                x = x0 + dx
                y = y0 + dy
                pix.append((x, y, self.color))
            out.append(pix)
        return out

    def _build_log_payload(self, patron_nombre: str, frames: List[Frame], mode: str) -> Dict[str, Any]:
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
        }
        return payload

    def _start_play(self, mode: str) -> None:
        if self.playback.is_playing():
            self._info("Ya hay una reproduccion en curso. Cancelala primero.")
            return

        frames_xy = self._generar_frames_xy()
        if not frames_xy:
            self._info("No hay frames para reproducir.")
            return

        self._last_frames_xy = frames_xy
        frames = self._to_play_frames(frames_xy)

        # Guardar registro por reproduccion con nombre por timestamp
        payload = self._build_log_payload(self.combo_pat.currentText(), frames, mode)
        path = _save_reproduccion_log(BASE_DIR, payload)

        self._manual_active = (mode == "manual")
        req = PlayRequest(
            frames=frames,
            delay_ms=int(self.spin_speed.value()),
            rows=self.rows,
            cols=self.cols,
            mode=mode,
        )
        self.playback.play(req)

        if self._manual_active:
            self.btn_next.setEnabled(True)

        self._info(f"Registro guardado en: {path}")

    @Slot()
    def _reproducir_auto(self) -> None:
        self._start_play("auto")

    @Slot()
    def _reproducir_manual(self) -> None:
        self._start_play("manual")

    @Slot()
    def _next_step(self) -> None:
        self.playback.next_step()

    @Slot()
    def _guardar_json(self) -> None:
        if not self._last_frames_xy:
            self._last_frames_xy = self._generar_frames_xy()

        if not self._last_frames_xy:
            self._info("No hay frames para guardar.")
            return

        nombre, ok = QInputDialog.getText(self, "Guardar patron", "Nombre JSON (patron):")
        if not ok:
            return
        nombre = (nombre or "").strip()
        if not nombre:
            return

        path = guardar_json(nombre, self._last_frames_xy, self.color)
        self._info(f"Patron guardado en {path}")

    @Slot()
    def _back(self) -> None:
        if self.playback.is_playing():
            self.playback.stop()
        self.go_back_callback()
