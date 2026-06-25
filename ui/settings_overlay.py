from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSpinBox, QComboBox, QSlider, QPushButton
from PyQt5.QtCore import Qt

class SettingsOverlay(QWidget):
    """Semi-translucent settings overlay panel."""
    def __init__(self, parent=None, save_callback=None, cancel_callback=None):
        super().__init__(parent)
        self.save_callback = save_callback
        self.cancel_callback = cancel_callback
        
        # Transparent overlay
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            SettingsOverlay {
                background-color: rgba(15, 23, 42, 0.96);
                border-radius: 12px;
            }
            QLabel {
                color: #F8FAFC;
                font-family: 'Segoe UI';
                font-size: 13px;
            }
            QLabel#Title {
                font-size: 18px;
                font-weight: bold;
                color: #6366F1;
                margin-bottom: 15px;
            }
            QSpinBox {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 14px;
                font-family: 'Segoe UI';
            }
            QSpinBox:focus {
                border: 1px solid #6366F1;
            }
            QComboBox {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 13px;
                font-family: 'Segoe UI';
            }
            QComboBox:focus {
                border: 1px solid #6366F1;
            }
            QComboBox QAbstractItemView {
                background-color: #1E293B;
                color: #F8FAFC;
                selection-background-color: #6366F1;
                selection-color: #FFFFFF;
                border: 1px solid #475569;
            }
            QSlider::groove:horizontal {
                border: 1px solid #475569;
                height: 6px;
                background: #1E293B;
                margin: 2px 0;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #6366F1;
                border: none;
                width: 14px;
                height: 14px;
                margin: -4px 0;
                border-radius: 7px;
            }
            QSlider::handle:horizontal:hover {
                background: #4F46E5;
            }
            QPushButton#SaveBtn {
                background-color: #6366F1;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton#SaveBtn:hover {
                background-color: #4F46E5;
            }
            QPushButton#CancelBtn {
                background-color: #334155;
                color: #F8FAFC;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 13px;
            }
            QPushButton#CancelBtn:hover {
                background-color: #475569;
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(12)
        
        title = QLabel("Settings", self)
        title.setObjectName("Title")
        layout.addWidget(title)
        
        # Focus Duration
        focus_label = QLabel("Focus Duration (minutes):", self)
        self.focus_spin = QSpinBox(self)
        self.focus_spin.setRange(1, 240)
        layout.addWidget(focus_label)
        layout.addWidget(self.focus_spin)
        
        # Checkpoint Duration
        check_label = QLabel("Notification Interval (minutes):", self)
        self.check_spin = QSpinBox(self)
        self.check_spin.setRange(1, 60)
        layout.addWidget(check_label)
        layout.addWidget(self.check_spin)
        
        # Pre-Focus Duration
        prep_label = QLabel("Pre-Focus Prep Timer (seconds):", self)
        self.prep_spin = QSpinBox(self)
        self.prep_spin.setRange(5, 300)
        layout.addWidget(prep_label)
        layout.addWidget(self.prep_spin)

        # Background Sound selection
        bg_sound_label = QLabel("Background Binaural Beats:", self)
        self.bg_sound_combo = QComboBox(self)
        self.bg_sound_combo.addItem("Off", "off")
        self.bg_sound_combo.addItem("Space Drone (40Hz Gamma)", "deep_focus")
        self.bg_sound_combo.addItem("Lofi Focus Beats (15Hz Beta)", "energize")
        self.bg_sound_combo.addItem("Cathedral Meditation (8Hz Alpha)", "calm")
        self.bg_sound_combo.addItem("Pure Ocean Waves (Brown Noise)", "brown_noise")
        layout.addWidget(bg_sound_label)
        layout.addWidget(self.bg_sound_combo)
        
        # Background Volume slider
        bg_vol_layout = QHBoxLayout()
        bg_volume_label = QLabel("Background Volume:", self)
        self.bg_volume_val_label = QLabel("30%", self)
        self.bg_volume_val_label.setStyleSheet("color: #6366F1; font-weight: bold;")
        bg_vol_layout.addWidget(bg_volume_label)
        bg_vol_layout.addStretch()
        bg_vol_layout.addWidget(self.bg_volume_val_label)
        
        self.bg_volume_slider = QSlider(Qt.Horizontal, self)
        self.bg_volume_slider.setRange(0, 100)
        self.bg_volume_slider.setValue(30)
        self.bg_volume_slider.valueChanged.connect(lambda v: self.bg_volume_val_label.setText(f"{v}%"))
        
        layout.addLayout(bg_vol_layout)
        layout.addWidget(self.bg_volume_slider)
        
        layout.addStretch()
        
        # Buttons Row
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        self.save_btn = QPushButton("Save", self)
        self.save_btn.setObjectName("SaveBtn")
        self.save_btn.clicked.connect(self.on_save)
        
        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.setObjectName("CancelBtn")
        self.cancel_btn.clicked.connect(self.on_cancel)
        
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addLayout(btn_layout)
  
    def load_current_settings(self, settings):
        self.focus_spin.setValue(settings.get("focus_duration_minutes", 90))
        self.check_spin.setValue(settings.get("notification_interval_minutes", 10))
        self.prep_spin.setValue(settings.get("pre_focus_seconds", 60))
        
        # Load background sound settings
        bg_sound = settings.get("bg_sound", "deep_focus")
        index = self.bg_sound_combo.findData(bg_sound)
        if index >= 0:
            self.bg_sound_combo.setCurrentIndex(index)
            
        vol = settings.get("bg_volume", 30)
        self.bg_volume_slider.setValue(vol)
        self.bg_volume_val_label.setText(f"{vol}%")
  
    def on_save(self):
        new_settings = {
            "focus_duration_minutes": self.focus_spin.value(),
            "notification_interval_minutes": self.check_spin.value(),
            "pre_focus_seconds": self.prep_spin.value(),
            "bg_sound": self.bg_sound_combo.currentData(),
            "bg_volume": self.bg_volume_slider.value()
        }
        if self.save_callback:
            self.save_callback(new_settings)

    def on_cancel(self):
        if self.cancel_callback:
            self.cancel_callback()
