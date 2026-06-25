from PyQt5.QtWidgets import QPushButton

class TitleBarButton(QPushButton):
    """Custom title bar button with hover animations and larger emojis."""
    def __init__(self, text, parent=None, hover_color="#374151"):
        super().__init__(text, parent)
        self.hover_color = hover_color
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
