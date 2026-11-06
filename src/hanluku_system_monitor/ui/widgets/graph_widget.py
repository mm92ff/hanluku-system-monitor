# ui/widgets/graph_widget.py
import time
import math
from typing import Dict, List, Tuple

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


class GraphWidget(QWidget):
    """Ein Widget zur Darstellung von Sensor-Verlaufsdaten als Liniendiagramm."""

    def __init__(self, parent: QWidget = None, translator=None):
        super().__init__(parent)
        self.setMinimumHeight(200)
        self.translator = translator
        self.data: Dict[str, List[Tuple[float, float]]] = {}
        self.colors = [
            "#00FFFF",
            "#FF8C00",
            "#FF00FF",
            "#00FF00",
            "#FFFF00",
            "#DA70D6",
            "#FF5500",
        ]
        self.padding = 50
        self.current_unit = ""

    def set_data(self, data: Dict[str, List[Tuple[float, float]]], current_unit: str = ""):
        """Setzt die anzuzeigenden Daten und fordert eine Neuzeichnung an."""
        self.data = data
        self.current_unit = current_unit
        self.update()

    def paintEvent(self, event):
        """Zeichnet das Diagramm."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#282828"))

        if not self.data or not any(self._valid_value(value) for points in self.data.values() for _, value in points):
            self._draw_no_data_text(painter)
            return

        min_val, max_val, min_ts, max_ts = self._get_data_bounds()
        self._draw_axes_and_grid(painter, min_val, max_val, min_ts, max_ts)
        self._draw_graphs(painter, min_val, max_val, min_ts, max_ts)

    def _get_data_bounds(self) -> Tuple[float, float, float, float]:
        """Ermittelt die Min/Max-Werte fuer Werte und Zeitstempel."""
        all_values = [value for points in self.data.values() for _, value in points if self._valid_value(value)]
        all_timestamps = [point[0] for points in self.data.values() for point in points]

        min_val = min(0, min(all_values)) if all_values else 0
        max_val = max(0, max(all_values)) if all_values else 100
        min_ts = min(all_timestamps) if all_timestamps else time.time() - 3600
        max_ts = max(all_timestamps) if all_timestamps else time.time()

        if max_val == min_val:
            max_val += 1
        max_val *= 1.1
        if max_ts == min_ts:
            max_ts += 1

        return min_val, max_val, min_ts, max_ts

    def _draw_axes_and_grid(
        self,
        painter: QPainter,
        min_v: float,
        max_v: float,
        min_t: float,
        max_t: float,
    ):
        """Zeichnet die Achsen, das Gitter und die Beschriftungen."""
        painter.setPen(QPen(QColor("#555")))
        self.padding = max(50, QFontMetrics(QFont('Fira Code', 9)).horizontalAdvance(f'{max_v:.2f}{self.current_unit}') + 12)
        font = QFont("Fira Code", 9)
        painter.setFont(font)
        fm = QFontMetrics(font)

        num_y_labels = 5
        for i in range(num_y_labels + 1):
            val = min_v + (max_v - min_v) * i / num_y_labels
            y = self.height() - self.padding - (val - min_v) / (max_v - min_v) * (
                self.height() - 2 * self.padding
            )
            painter.setPen(QPen(QColor("#555")))
            painter.drawLine(self.padding, y, self.width() - self.padding, y)

            precision = 2 if max_v - min_v < 10 else 0
            label = f"{val:.{precision}f}{self.current_unit}"
            painter.setPen(QColor("#ccc"))
            painter.drawText(
                self.padding - fm.horizontalAdvance(label) - 5,
                y + fm.height() / 4,
                label,
            )

        num_x_labels = 4
        for i in range(num_x_labels + 1):
            ts = min_t + (max_t - min_t) * i / num_x_labels
            x = self.padding + (ts - min_t) / (max_t - min_t) * (
                self.width() - 2 * self.padding
            )
            if i > 0:
                painter.setPen(QPen(QColor("#555")))
                painter.drawLine(x, self.padding, x, self.height() - self.padding)
            label = time.strftime("%H:%M", time.localtime(ts))
            painter.setPen(QColor("#ccc"))
            painter.drawText(
                x - fm.horizontalAdvance(label) / 2,
                self.height() - self.padding + fm.height() + 5,
                label,
            )

    def _draw_graphs(
        self,
        painter: QPainter,
        min_v: float,
        max_v: float,
        min_t: float,
        max_t: float,
    ):
        """Zeichnet die eigentlichen Graphen."""
        plot_width = self.width() - 2 * self.padding
        plot_height = self.height() - 2 * self.padding

        for i, (metric_key, points) in enumerate(self.data.items()):
            if not points:
                continue

            pen = QPen(QColor(self.colors[i % len(self.colors)]))
            pen.setWidth(2)
            painter.setPen(pen)

            for segment in self._segments(points):
                polygon_points = []
                for timestamp, value in segment:
                    x = self.padding + ((timestamp - min_t) / (max_t - min_t)) * plot_width
                    y = self.height() - self.padding - ((value - min_v) / (max_v - min_v)) * plot_height
                    polygon_points.append(QPointF(x, y))
                if len(polygon_points) > 1:
                    painter.drawPolyline(QPolygonF(polygon_points))
                elif polygon_points:
                    painter.drawEllipse(polygon_points[0], 2, 2)

    @staticmethod
    def _valid_value(value):
        return isinstance(value, (int, float)) and math.isfinite(value)

    @classmethod
    def _segments(cls, points):
        segment = []
        for timestamp, value in points:
            if cls._valid_value(value):
                segment.append((timestamp, value))
            elif segment:
                yield segment
                segment = []
        if segment:
            yield segment

    def _draw_no_data_text(self, painter: QPainter):
        """Zeigt eine Nachricht an, wenn keine Daten vorhanden sind."""
        painter.setPen(Qt.GlobalColor.white)
        painter.setFont(QFont("Arial", 12))
        text = (
            self.translator.translate("graph_no_data")
            if self.translator
            else "Select a sensor to display its history."
        )
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, text)
