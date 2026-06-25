"""Module implementing a custom circular countdown progress widget for PyQt5."""

from typing import Optional
from PyQt5.QtWidgets import QWidget
from PyQt5.QtGui import QPainter, QPen, QColor, QFont, QPaintEvent
from PyQt5.QtCore import Qt, QRectF


class CircularProgress(QWidget):
    """Custom circular progress widget that draws progress rings for active focus blocks."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Initialize the CircularProgress widget.

        Args:
            parent (Optional[QWidget]): Parent Qt widget.
        """
        super().__init__(parent)
        self.progress: float = 0.0  # 0.0 to 1.0 representing elapsed session time
        self.checkpoint_progress: float = (
            0.0  # 0.0 to 1.0 representing progress towards 10-min chime
        )
        self.time_text: str = "00:00"
        self.subtitle_text: str = "Ready"
        self.mode: str = "ready"  # "ready", "pre_focus", "focus"
        self.paused: bool = False

        self.setMinimumSize(240, 240)

    def set_data(
        self,
        progress: float,
        checkpoint_progress: float,
        time_text: str,
        subtitle_text: str,
        mode: str,
        paused: bool = False,
    ) -> None:
        """Update the widget dataset and schedule a repaint event.

        Args:
            progress (float): Fraction of focus block completed (0.0 to 1.0).
            checkpoint_progress (float): Fraction of intermediate block completed (0.0 to 1.0).
            time_text (str): Main countdown text (e.g., "90:00").
            subtitle_text (str): Actionable subtitle description (e.g., "Chime in: 10:00").
            mode (str): Application state mode string.
            paused (bool): Flag indicating if the timer is paused.
        """
        self.progress = max(0.0, min(1.0, progress))
        self.checkpoint_progress = max(0.0, min(1.0, checkpoint_progress))
        self.time_text = time_text
        self.subtitle_text = subtitle_text
        self.mode = mode
        self.paused = paused
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Handle custom drawing for progress rings and time texts.

        Args:
            event (QPaintEvent): Paint event parameters.
        """
        painter: QPainter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        width: float = float(self.width())
        height: float = float(self.height())
        size: float = min(width, height) - 24.0

        # Center coordinates
        cx: float = width / 2.0
        cy: float = height / 2.0

        # Rectangles for drawing rings
        # Main Outer Ring
        outer_radius: float = size / 2.0
        outer_rect: QRectF = QRectF(
            cx - outer_radius, cy - outer_radius, outer_radius * 2.0, outer_radius * 2.0
        )

        # Inner Checkpoint Ring (slightly smaller)
        inner_radius: float = outer_radius - 14.0
        inner_rect: QRectF = QRectF(
            cx - inner_radius, cy - inner_radius, inner_radius * 2.0, inner_radius * 2.0
        )

        # Decide Colors based on Mode
        if self.mode == "focus":
            # Deep Indigo / Neon Cyan Theme
            base_color: QColor = QColor(63, 81, 181, 30)  # Faint Indigo
            progress_color: QColor = QColor(99, 102, 241)  # Bright Indigo
            if self.paused:
                progress_color = QColor(148, 163, 184)  # Muted slate when paused

            checkpoint_base: QColor = QColor(6, 182, 212, 20)  # Faint Cyan
            checkpoint_color: QColor = QColor(6, 182, 212)  # Cyan
            if self.paused:
                checkpoint_color = QColor(148, 163, 184, 150)

            state_label_color: QColor = QColor(129, 140, 248)  # Indigo-accent
            state_text: str = "FOCUSING" if not self.paused else "PAUSED"

        elif self.mode == "pre_focus":
            # Emerald Green Theme
            base_color = QColor(16, 185, 129, 25)
            progress_color = QColor(52, 211, 153)  # Emerald Mint
            if self.paused:
                progress_color = QColor(148, 163, 184)

            checkpoint_base = QColor(0, 0, 0, 0)  # Hide checkpoint ring during prep
            checkpoint_color = QColor(0, 0, 0, 0)

            state_label_color = QColor(52, 211, 153)
            state_text = "GET READY" if not self.paused else "PREP PAUSED"

        else:  # "ready" state
            base_color = QColor(255, 255, 255, 15)
            progress_color = QColor(255, 255, 255, 60)
            checkpoint_base = QColor(0, 0, 0, 0)
            checkpoint_color = QColor(0, 0, 0, 0)
            state_label_color = QColor(148, 163, 184)
            state_text = "IDLE"

        # Start angles: 12 o'clock is 90 degrees in Qt
        # Qt uses 1/16th of a degree for angles, positive is counter-clockwise.
        # We want to draw clockwise, so span is negative.
        start_angle: int = 90 * 16
        outer_span: int = int(-360 * 16 * self.progress)
        inner_span: int = int(-360 * 16 * self.checkpoint_progress)

        # Draw Outer Ring Background
        pen_outer_bg: QPen = QPen(
            base_color, 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin
        )
        painter.setPen(pen_outer_bg)
        painter.drawEllipse(outer_rect)

        # Draw Outer Progress Arc
        if self.progress > 0:
            pen_outer: QPen = QPen(
                progress_color, 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin
            )
            painter.setPen(pen_outer)
            painter.drawArc(outer_rect, start_angle, outer_span)

        # Draw Inner Checkpoint Ring Background (only if visible)
        if checkpoint_base.alpha() > 0:
            pen_inner_bg: QPen = QPen(
                checkpoint_base, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin
            )
            painter.setPen(pen_inner_bg)
            painter.drawEllipse(inner_rect)

        # Draw Inner Checkpoint Arc
        if checkpoint_color.alpha() > 0 and self.checkpoint_progress > 0:
            pen_inner: QPen = QPen(
                checkpoint_color, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin
            )
            painter.setPen(pen_inner)
            painter.drawArc(inner_rect, start_angle, inner_span)

        # --- Draw Text ---
        # 1. State text (small top)
        font_state: QFont = QFont("Segoe UI", 9, QFont.Bold)
        font_state.setLetterSpacing(QFont.AbsoluteSpacing, 2)
        painter.setFont(font_state)
        painter.setPen(state_label_color)
        painter.drawText(
            QRectF(0.0, cy - 45.0, width, 20.0), Qt.AlignCenter, state_text
        )

        # 2. Main Countdown text (big middle)
        font_time: QFont = QFont("Segoe UI", 32, QFont.Bold)
        painter.setFont(font_time)
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(
            QRectF(0.0, cy - 20.0, width, 50.0), Qt.AlignCenter, self.time_text
        )

        # 3. Subtitle (small bottom)
        font_sub: QFont = QFont("Segoe UI", 9, QFont.Medium)
        painter.setFont(font_sub)
        painter.setPen(QColor(148, 163, 184))
        painter.drawText(
            QRectF(0.0, cy + 30.0, width, 20.0), Qt.AlignCenter, self.subtitle_text
        )

        painter.end()
