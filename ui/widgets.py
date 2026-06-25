"""Module defining custom UI widgets for the Focus Work Time application."""

from typing import Optional
from PyQt5.QtWidgets import QPushButton, QWidget


class TitleBarButton(QPushButton):
    """Custom title bar button with hover animations and larger emojis."""

    def __init__(
        self, text: str, parent: Optional[QWidget] = None, hover_color: str = "#374151"
    ) -> None:
        """Initialize the custom title bar button.

        Args:
            text (str): Display text/emoji of the button.
            parent (Optional[QWidget]): Parent Qt widget.
            hover_color (str): CSS hex or name string for background color on hover.
        """
        super().__init__(text, parent)
        self.hover_color: str = hover_color
        self.setFixedSize(32, 32)
        self.setFlat(True)
        self.setStyleSheet(f"""
            QPushButton {{
                color: #94A3B8;
                border: none;
                border-radius: 6px;
                font-family: 'Segoe UI Emoji', 'Segoe UI', 'Segoe UI Symbol', sans-serif;
                font-size: 15px;
                padding: 0px;
            }}
            QPushButton:hover {{
                background-color: {hover_color};
                color: #F8FAFC;
            }}
            QPushButton[pinned="true"] {{
                color: #6366F1;
            }}
        """)
