from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple, Dict, Any
from datetime import datetime

from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QSpinBox,
    QMessageBox,
    QDoubleSpinBox,
    QFrame,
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
    # Resumen liviano del orden de encendido por frame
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


class PatronesGuardadosPage(QWidget):
    def __init__(
        self,
        playback,
        go_back_callback,
        dir_patrones: Path | None = None,
        base_dir: Path | None = None,
        rows: int = 64,
        cols: int = 64,
    ) -> None:
        super().__init__()

        self.playback = playback
        self.go_back_callback = go_back_callback

        self.rows = rows
        self.cols = cols

        self.base_dir = base_dir or Path("/home/eysi/Programa")
        self.dir_patrones = dir_patrones or (self.base_dir / "patrones")

        self._manual_active = False

        root = QVBoxLayout(self)

        title = QLabel("Patrones guardados")
        title.setStyleSheet("font-size: 18px;")
        root.addWidget(title)

        row_pat = QHBoxLayout()
        row_pat.addWidget(QLabel("Selecciona patron:"))
        self.combo_patron = QComboBox()
        row_pat.addWidget(self.combo_patron, 1)
        btn_refresh = QPushButton("Actualizar lista")
        btn_refresh.clicked.connect(self._refresh_list)
        row_pat.addWidget(btn_refresh)
        root.addLayout(row_pat)

        row_vel = QHBoxLayout()
        row_vel.addWidget(QLabel("Velocidad (ms por frame):"))
        self.spin_vel = QSpinBox()
        self.spin_vel.setRange(1, 2000)
        self.spin_vel.setValue(300)
        row_vel.addWidget(self.spin_vel)
        row_vel.addStretch(1)
        root.addLayout(row_vel)

        root.addWidget(self._hline())

        # Configuracion experimento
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

        self.btn_play = QPushButton("Reproducir")
        self.btn_play.clicked.connect(self._on_play_clicked)
        row_btn.addWidget(self.btn_play)

        self.btn_play_manual = QPushButton("Reproduccion manual")
        self.btn_play_manual.clicked.connect(self._on_play_manual_clicked)
        row_btn.addWidget(self.btn_play_manual)

        self.btn_next = QPushButton("Siguiente frame")
        self.btn_next.clicked.connect(self._on_next_clicked)
        self.btn_next.setEnabled(False)
        row_btn.addWidget(self.btn_next)

        self.btn_cancel_local = QPushButton("Cancelar reproduccion")
        self.btn_cancel_local.clicked.connect(self._on_cancel_clicked)
        row_btn.addWidget(self.btn_cancel_local)

        self.btn_back = QPushButton("Volver al menu")
        self.btn_back.clicked.connect(self._on_back_clicked)
        row_btn.addWidget(self.btn_back)

        row_btn.addStretch(1)
        root.addLayout(row_btn)

        root.addStretch(1)

        self.playback.playing_changed.connect(self._on_playing_changed)
        self._on_playing_changed(self.playback.is_playing())

        self._refresh_list()

    def _hline(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        return line

    @Slot(bool)
    def _on_playing_changed(self, playing: bool) -> None:
        self.btn_play.setEnabled(not playing)
        self.btn_play_manual.setEnabled(not playing)
        self.btn_cancel_local.setEnabled(playing)

        if not playing:
            self._manual_active = False
        self.btn_next.setEnabled(playing and self._manual_active)

    def _show_info(self, msg: str) -> None:
        QMessageBox.information(self, "Info", msg)

    def _show_error(self, msg: str) -> None:
        QMessageBox.critical(self, "Error", msg)

    def _refresh_list(self) -> None:
        self.combo_patron.clear()

        if not self.dir_patrones.exists():
            self._show_info("No existe la carpeta de patrones guardados.")
            return

        archivos = sorted(self.dir_patrones.glob("*.json"))
        if not archivos:
            self._show_info("No hay patrones guardados.")
            return

        for p in archivos:
            self.combo_patron.addItem(p.stem)

        self.combo_patron.setCurrentIndex(0)

    def _load_frames_from_json(self, nombre: str) -> List[Frame]:
        path = self.dir_patrones / f"{nombre}.json"
        with open(path, "r") as f:
            data = json.load(f)

        frames: List[Frame] = []
        for fr in data.get("frames", []):
            pix: Frame = []
            for item in fr.get("datos", []):
                x, y, col = item
                r, g, b = col
                pix.append((int(x), int(y), (int(r), int(g), int(b))))
            frames.append(pix)
        return frames

    def _build_log_payload(self, patron_nombre: str, frames: List[Frame], mode: str) -> Dict[str, Any]:
        leds_x = int(self.spin_ledx.value())
        leds_y = int(self.spin_ledy.value())
        size_m = float(self.spin_size_m.value())
        dist_m = float(self.spin_dist_m.value())
        lambda_nm = float(self.spin_lambda.value())
        vel_ms = int(self.spin_vel.value())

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
            self._show_info("Ya hay una reproduccion en curso. Cancelala primero.")
            return

        patron = self.combo_patron.currentText().strip()
        if not patron:
            self._show_info("Selecciona un patron primero.")
            return

        try:
            frames = self._load_frames_from_json(patron)
            if not frames:
                self._show_info(f"El patron '{patron}' no tiene frames.")
                return

            # Guardar log de reproduccion con nombre por timestamp
            payload = self._build_log_payload(patron, frames, mode)
            path = _save_reproduccion_log(self.base_dir, payload)

            # Iniciar reproduccion
            self._manual_active = (mode == "manual")
            req = PlayRequest(
                frames=frames,
                delay_ms=int(self.spin_vel.value()),
                rows=self.rows,
                cols=self.cols,
                mode=mode,
            )
            self.playback.play(req)

            if self._manual_active:
                self.btn_next.setEnabled(True)

            self._show_info(f"Registro guardado en: {path}")
        except Exception as e:
            self._manual_active = False
            self._show_error(f"No se pudo iniciar reproduccion: {e}")

    @Slot()
    def _on_play_clicked(self) -> None:
        self._start_play("auto")

    @Slot()
    def _on_play_manual_clicked(self) -> None:
        self._start_play("manual")

    @Slot()
    def _on_next_clicked(self) -> None:
        self.playback.next_step()

    @Slot()
    def _on_cancel_clicked(self) -> None:
        self.playback.stop()

    @Slot()
    def _on_back_clicked(self) -> None:
        if self.playback.is_playing():
            self.playback.stop()
        self.go_back_callback()
