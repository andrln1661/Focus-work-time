import os
import random
import logging
import threading
import subprocess

from PyQt5.QtWidgets import (
    QMainWindow, QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
    QLabel, QLineEdit, QPushButton, QFrame, QGraphicsDropShadowEffect, 
    QSystemTrayIcon, QMenu, QAction
)
from PyQt5.QtCore import QTimer, Qt, QPoint, QUrl
from PyQt5.QtGui import QIcon, QPixmap, QColor, QFont, QPen, QBrush, QPainter
from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent, QAudioOutput, QAudioFormat, QAudio

try:
    import winsound
except ImportError:
    winsound = None

from core.settings_manager import SettingsManager
from core.history_tracker import HistoryTracker
from core.sound_generator import ensure_sounds_generated
from core.audio_engine import AudioGeneratorThread
from ui.circular_progress import CircularProgress
from ui.settings_overlay import SettingsOverlay
from ui.widgets import TitleBarButton

logger = logging.getLogger(__name__)

ERGO_TIPS = [
    "Postural Oxygenation: Roll shoulders back and sit tall. Slouching cuts lung capacity by up to 30%, starving your brain of focus-essential oxygen.",
    "Eliminate Hidden Load: Tense muscles create 'invisible' cognitive load. Shift your position or stand for 10 seconds to save executive brain energy.",
    "Attention Restoration: Relax your eyes! Look 20 feet away for 20 seconds. Microbreaks prevent sensory saturation and restore working memory.",
    "Active Recovery: Perform an active movement break (stand or stretch). Active pauses reduce physical discomfort and reboot focus better than sitting still.",
    "Lower Body Circulation: Squeeze and contract your glutes for 10 seconds. Reactivating major muscles counteracts prolonged sitting stiffness.",
    "Prevent Neck Strain: Gently tilt your head side-to-side. Keeping the neck aligned reduces information-processing errors and visual fatigue.",
    "Ankle & Calf Pumps: Roll your ankles and stretch your calves. This activates the 'muscle pump' of the lower leg to improve venous return to the heart."
]

PRE_FOCUS_TIPS = [
    "Cognitive Capacity: Silence your phone and place it out of sight. A visible phone consumes brain resources even if turned off.",
    "Singular Objective: Define exactly ONE task. Multitasking drains your executive control and increases task error rates by 40%.",
    "Reduce Visual Clutter: Clear physical papers from your desk. Visual clutter competes for neural representation, limiting focus.",
    "Hydration Check-in: Prepare a glass of water. Just 1-2% dehydration impairs working memory, concentration, and psychomotor speed.",
    "Acoustic Flow: Put on focus music or brown noise. Consistent background frequencies shield the brain from sudden distracting sounds.",
    "Breathing Priming: Take 3 slow abdominal breaths. Deep exhalations trigger your parasympathetic nervous system to reduce work anxiety."
]

class DeepFocusTimer(QMainWindow):
    def __init__(self):
        super().__init__()
        
        # Managers
        self.settings_manager = SettingsManager()
        self.session_tracker = HistoryTracker()
        
        # Core State Configuration
        self.settings = self.settings_manager.load_settings()

        # Audio pipelines initialization
        self.chime_player = QMediaPlayer()
        
        # Real-time audio stream output setup (Push Mode)
        self.audio_format = QAudioFormat()
        self.audio_format.setSampleRate(44100)
        self.audio_format.setChannelCount(2)
        self.audio_format.setSampleSize(16)
        self.audio_format.setCodec("audio/pcm")
        self.audio_format.setByteOrder(QAudioFormat.LittleEndian)
        self.audio_format.setSampleType(QAudioFormat.SignedInt)
        
        self.audio_output = QAudioOutput(self.audio_format, self)
        # Set buffer size to about 160ms (4 chunks of 40ms) to prevent glitches
        self.audio_output.setBufferSize(7056 * 4)
        self.out_device = self.audio_output.start()
        
        self.synth_sample_rate = 44100
        self.audio_data_buffer = bytearray()
        
        # Start background audio generator thread
        self.audio_thread = AudioGeneratorThread(self.synth_sample_rate)
        self.audio_thread.start()
        
        # Clean up thread on exit
        QApplication.instance().aboutToQuit.connect(self.cleanup_thread)
        
        # Periodic timer (40ms) to push audio chunks into the QAudioOutput buffer
        self.audio_timer = QTimer(self)
        self.audio_timer.timeout.connect(self.push_audio)
        self.audio_timer.start(40)
        
        # Auto-generate sound files if they are missing
        ensure_sounds_generated()

        self.current_state = "ready"     # "ready", "pre_focus", "focus", "paused"
        self.previous_state = "ready"    # Useful when pausing/resuming
        
        # Timers
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.pre_focus_seconds_total = self.settings["pre_focus_seconds"]
        
        self.timer_seconds_left = self.total_focus_seconds
        self.elapsed_focus_seconds = 0
        self.tip_cycle_seconds = 0
        
        # Dragging support
        self.drag_position = QPoint()
        
        self.init_ui()
        self.setup_system_tray()
        
        # High-precision timer ticking every 1 second
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.on_clock_tick)
        
        # Suspend audio output initially since state is "ready"
        self.stop_bg_sound()
        
        self.update_ui_state()

    def init_ui(self):
        # Frameless, transparent, always on top
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowSystemMenuHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(340, 550)
        
        # Outer Glowing Frame Container
        self.main_container = QFrame(self)
        self.main_container.setObjectName("MainContainer")
        self.main_container.setGeometry(10, 10, 320, 530)
        
        # Styled dark midnight window QSS
        self.main_container.setStyleSheet("""
            QFrame#MainContainer {
                background-color: #0F172A;
                border: 1px solid #1E293B;
                border-radius: 12px;
            }
            QLabel {
                font-family: 'Segoe UI';
            }
            QLineEdit {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 12px;
                font-family: 'Segoe UI';
                font-size: 13px;
            }
            QLineEdit:focus {
                border: 1px solid #6366F1;
            }
            QPushButton {
                font-family: 'Segoe UI';
                font-weight: bold;
                font-size: 13px;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
            }
            QPushButton#StartBtn {
                background-color: #6366F1;
                color: #FFFFFF;
            }
            QPushButton#StartBtn:hover {
                background-color: #4F46E5;
            }
            QPushButton#StartBtn[mode="pre_focus"] {
                background-color: #10B981;
            }
            QPushButton#StartBtn[mode="pre_focus"]:hover {
                background-color: #059669;
            }
            QPushButton#StartBtn[mode="paused"] {
                background-color: #64748B;
            }
            QPushButton#StartBtn[mode="paused"]:hover {
                background-color: #475569;
            }
            QPushButton#ResetBtn {
                background-color: #1E293B;
                color: #94A3B8;
                border: 1px solid #334155;
            }
            QPushButton#ResetBtn:hover {
                background-color: #334155;
                color: #F8FAFC;
            }
            QPushButton#SettingsBtn {
                background-color: transparent;
                color: #94A3B8;
                border: none;
                font-size: 16px;
                padding: 4px;
            }
            QPushButton#SettingsBtn:hover {
                color: #F8FAFC;
            }
        """)
        
        # Add Drop Shadow to the container
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 4)
        self.main_container.setGraphicsEffect(shadow)
        
        # Layouts
        main_layout = QVBoxLayout(self.main_container)
        main_layout.setContentsMargins(15, 10, 15, 15)
        main_layout.setSpacing(8)
        
        # --- TITLE BAR ---
        title_bar = QHBoxLayout()
        
        # App Title
        title_label = QLabel("DEEP FOCUS", self)
        title_label.setStyleSheet("color: #6366F1; font-weight: 800; font-size: 11px; letter-spacing: 2px;")
        title_bar.addWidget(title_label)
        title_bar.addStretch()
        
        # Mute toggle button
        self.mute_btn = TitleBarButton("🔊", self)
        self.mute_btn.setToolTip("Toggle sound notifications")
        self.mute_btn.clicked.connect(self.toggle_mute)
        title_bar.addWidget(self.mute_btn)
        
        # Pins (always on top toggle)
        self.pin_btn = TitleBarButton("📌", self)
        self.pin_btn.setToolTip("Toggle always on top")
        self.pin_btn.clicked.connect(self.toggle_always_on_top)
        title_bar.addWidget(self.pin_btn)
        
        # Minimize
        min_btn = TitleBarButton("─", self)
        min_btn.clicked.connect(self.showMinimized)
        title_bar.addWidget(min_btn)
        
        # Close
        close_btn = TitleBarButton("✕", self, hover_color="#EF4444")
        close_btn.clicked.connect(self.close)
        title_bar.addWidget(close_btn)
        
        main_layout.addLayout(title_bar)
        
        # --- TASK INPUT CARD ---
        task_layout = QVBoxLayout()
        task_layout.setSpacing(4)
        
        self.task_label = QLabel("What are you focusing on today?", self)
        self.task_label.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 600;")
        task_layout.addWidget(self.task_label)
        
        self.task_input = QLineEdit(self)
        self.task_input.setPlaceholderText("Enter your primary objective...")
        task_layout.addWidget(self.task_input)
        
        main_layout.addLayout(task_layout)
        
        # --- CIRCULAR TIMER ---
        self.progress_ring = CircularProgress(self)
        main_layout.addWidget(self.progress_ring, 0, Qt.AlignCenter)
        
        # --- TIP / ERGONOMIC BANNER ---
        self.tip_frame = QFrame(self)
        self.tip_frame.setStyleSheet("""
            QFrame {
                background-color: transparent;
                border: none;
            }
        """)
        tip_layout = QVBoxLayout(self.tip_frame)
        tip_layout.setContentsMargins(5, 0, 5, 0)
        tip_layout.setSpacing(4)
        
        self.tip_title = QLabel("TIPS FOR FOCUS", self)
        self.tip_title.setStyleSheet("color: #6366F1; font-weight: bold; font-size: 9px; letter-spacing: 1px;")
        self.tip_title.setAlignment(Qt.AlignCenter)
        tip_layout.addWidget(self.tip_title)
        
        self.tip_content = QLabel("Enter a task and start the countdown to trigger focus preparation.", self)
        self.tip_content.setWordWrap(True)
        self.tip_content.setStyleSheet("color: #E2E8F0; font-size: 11px; line-height: 14px;")
        self.tip_content.setAlignment(Qt.AlignCenter)
        tip_layout.addWidget(self.tip_content)
        
        main_layout.addWidget(self.tip_frame)
        
        # --- BUTTON CONTROLS ROW ---
        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(10)
        
        self.start_btn = QPushButton("Start Focus", self)
        self.start_btn.setObjectName("StartBtn")
        self.start_btn.clicked.connect(self.on_start_btn_clicked)
        
        self.reset_btn = QPushButton("Reset", self)
        self.reset_btn.setObjectName("ResetBtn")
        self.reset_btn.clicked.connect(self.reset_timer)
        
        self.settings_btn = QPushButton("⚙", self)
        self.settings_btn.setObjectName("SettingsBtn")
        self.settings_btn.setToolTip("Adjust timings")
        self.settings_btn.clicked.connect(self.toggle_settings_panel)
        
        controls_layout.addWidget(self.start_btn, 3)
        controls_layout.addWidget(self.reset_btn, 1)
        controls_layout.addWidget(self.settings_btn, 0)
        
        main_layout.addLayout(controls_layout)
        
        # --- FOOTER STATS ---
        footer_layout = QHBoxLayout()
        footer_layout.setContentsMargins(5, 5, 5, 0)
        
        # Decorative divider line
        divider = QFrame(self)
        divider.setFrameShape(QFrame.HLine)
        divider.setFrameShadow(QFrame.Sunken)
        divider.setStyleSheet("background-color: #1E293B; max-height: 1px; border: none;")
        main_layout.addWidget(divider)
        
        footer_label = QLabel("DAILY COMPLETED WORK", self)
        footer_label.setStyleSheet("color: #475569; font-weight: bold; font-size: 9px; letter-spacing: 1px;")
        footer_layout.addWidget(footer_label)
        footer_layout.addStretch()
        
        self.stats_label = QLabel("0h 00m", self)
        self.stats_label.setStyleSheet("color: #F8FAFC; font-weight: bold; font-size: 11px;")
        footer_layout.addWidget(self.stats_label)
        
        main_layout.addLayout(footer_layout)
        
        # Load settings overlays
        self.settings_panel = SettingsOverlay(self.main_container, self.save_settings, self.toggle_settings_panel)
        self.settings_panel.hide()
        
        # Sync pinned status and update total today
        self.update_always_on_top(self.settings.get("always_on_top", True))
        self.update_mute_style(self.settings.get("sound_muted", False))
        self.update_stats_display()

    # --- DRAG LOGIC FOR FRAMELESS WINDOW ---
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_position = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self.drag_position)
            event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.settings_panel.setGeometry(0, 0, self.main_container.width(), self.main_container.height())

    # --- SYSTEM TRAY NOTIFICATIONS ---
    def setup_system_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        
        # Create dynamic tray icon
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Draw background ring (indigo) and inner core (cyan)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(99, 102, 241)))
        painter.drawEllipse(2, 2, 28, 28)
        painter.setBrush(QBrush(QColor(6, 182, 212)))
        painter.drawEllipse(10, 10, 12, 12)
        painter.end()
        
        self.tray_icon.setIcon(QIcon(pixmap))
        
        # Tray context menu
        tray_menu = QMenu()
        restore_action = QAction("Open Timer", self)
        restore_action.triggered.connect(self.showNormal)
        tray_menu.addAction(restore_action)
        
        self.tray_play_action = QAction("Pause Focus", self)
        self.tray_play_action.triggered.connect(self.on_start_btn_clicked)
        tray_menu.addAction(self.tray_play_action)
        
        tray_menu.addSeparator()
        
        quit_action = QAction("Exit", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()
        
        # Open main window on tray double-click
        self.tray_icon.activated.connect(self.on_tray_activated)

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def show_windows_toast(self, title, message):
        """Sends silent native Windows toast notification via PowerShell WinRT XML API in a background thread."""
        # Escape single quotes for PowerShell
        title_esc = title.replace("'", "''")
        message_esc = message.replace("'", "''")
        
        ps_code = f"""
$AppId = '{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe'
[xml]$ToastTemplate = @"
<toast>
    <visual>
        <binding template="ToastText02">
            <text id="1">{title_esc}</text>
            <text id="2">{message_esc}</text>
        </binding>
    </visual>
    <audio silent="true"/>
</toast>
"@
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$XmlDocument = [Windows.Data.Xml.Dom.XmlDocument]::New()
$XmlDocument.LoadXml($ToastTemplate.OuterXml)
$Toast = [Windows.UI.Notifications.ToastNotification]::New($XmlDocument)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($AppId).Show($Toast)
"""
        def run_toast():
            try:
                # Run PowerShell silently as a subprocess to spawn the notification without native beep sound
                subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_code], capture_output=True, check=True)
                logger.info(f"Silent Windows toast notification sent successfully: '{title}' - '{message}'")
            except Exception as e:
                logger.error(f"PowerShell silent toast failed: {e}")
                # Fallback to standard tray icon showMessage if PowerShell fails (called on GUI thread)
                QTimer.singleShot(0, lambda: self.show_fallback_tray_message(title, message))

        threading.Thread(target=run_toast, daemon=True, name="ToastThread").start()

    def show_fallback_tray_message(self, title, message):
        if self.tray_icon.isVisible():
            self.tray_icon.showMessage(
                title,
                message,
                QSystemTrayIcon.Information,
                7000
            )

    # --- WINDOW DECORATOR UTILITIES ---
    def toggle_mute(self):
        is_muted = not self.settings.get("sound_muted", False)
        self.settings["sound_muted"] = is_muted
        self.settings_manager.save_settings(self.settings)
        self.update_mute_style(is_muted)
        
        # Dynamically mute/unmute the active background sound
        vol = self.settings.get("bg_volume", 30)
        sound_choice = "off"
        if self.current_state == "focus":
            sound_choice = self.settings.get("bg_sound", "deep_focus")
        elif self.current_state == "pre_focus":
            sound_choice = "calm"
            
        self.set_synth_sound(sound_choice, vol, is_muted)
        logger.info(f"Mute toggled. Sound is now: {'muted' if is_muted else 'unmuted'}")

    def update_mute_style(self, is_muted):
        self.mute_btn.setText("🔇" if is_muted else "🔊")
        self.mute_btn.setToolTip("Unmute chimes" if is_muted else "Mute chimes")

    def toggle_always_on_top(self):
        is_pinned = not self.settings.get("always_on_top", True)
        self.settings["always_on_top"] = is_pinned
        self.settings_manager.save_settings(self.settings)
        logger.info(f"Always-on-top toggled. Pinned state: {is_pinned}")
        self.update_always_on_top(is_pinned)

    def update_always_on_top(self, enabled):
        self.pin_btn.setText("📍" if enabled else "📌")
        self.pin_btn.setProperty("pinned", "true" if enabled else "false")
        self.pin_btn.style().unpolish(self.pin_btn)
        self.pin_btn.style().polish(self.pin_btn)
        
        # Dynamically set flags and show/hide window to refresh OS hooks
        pos = self.pos()
        if enabled:
            self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowStaysOnTopHint)
        self.show()
        self.move(pos)

    # --- UI STATE HANDLING & DISPLAY ---
    def update_ui_state(self):
        """Sets text elements and enables/disables UI components based on state."""
        # Enable QStyle sheets to re-evaluate properties
        self.start_btn.setProperty("mode", self.current_state)
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)
        
        if self.current_state == "ready":
            self.task_input.setEnabled(True)
            self.task_label.setText("What are you focusing on today?")
            self.start_btn.setText("Start Focus")
            self.tray_play_action.setText("Start Focus")
            self.tray_play_action.setEnabled(True)
            self.tip_title.setText("TIPS FOR FOCUS")
            self.tip_content.setText("Define a primary task above, then start the timer.")
            self.progress_ring.set_data(
                progress=0.0,
                checkpoint_progress=0.0,
                time_text=self.format_time(self.total_focus_seconds),
                subtitle_text="Ready",
                mode="ready"
            )
            
        elif self.current_state == "pre_focus":
            self.task_input.setEnabled(False)
            self.start_btn.setText("Pause Prep")
            self.tray_play_action.setText("Pause Prep")
            self.tip_title.setText("FOCUS PRIMING TIP")
            # Set the first prep tip immediately
            self.update_prep_tip()
            
            elapsed = self.settings["pre_focus_seconds"] - self.timer_seconds_left
            progress = elapsed / self.settings["pre_focus_seconds"] if self.settings["pre_focus_seconds"] > 0 else 0
            self.progress_ring.set_data(
                progress=progress,
                checkpoint_progress=0.0,
                time_text=self.format_time(self.timer_seconds_left),
                subtitle_text="Get Prepared",
                mode="pre_focus"
            )
            
        elif self.current_state == "focus":
            self.task_input.setEnabled(False)
            task_desc = self.task_input.text().strip() or "Deep Focus"
            self.task_label.setText(f"CURRENT TARGET:")
            self.task_input.setText(task_desc)
            
            self.start_btn.setText("Pause")
            self.tray_play_action.setText("Pause Focus")
            self.tip_title.setText("POSTURE CHECK-IN")
            
            # Progress Calculations
            elapsed = self.total_focus_seconds - self.timer_seconds_left
            progress = elapsed / self.total_focus_seconds if self.total_focus_seconds > 0 else 0
            
            # 10-minute (or customized interval) sub-timer calculations
            checkpoint_limit = self.settings["notification_interval_minutes"] * 60
            checkpoint_elapsed = self.elapsed_focus_seconds % checkpoint_limit
            checkpoint_progress = checkpoint_elapsed / checkpoint_limit
            
            # Calculate time to next chime
            next_chime_seconds = checkpoint_limit - checkpoint_elapsed
            
            self.progress_ring.set_data(
                progress=progress,
                checkpoint_progress=checkpoint_progress,
                time_text=self.format_time(self.timer_seconds_left),
                subtitle_text=f"Chime in: {self.format_time(next_chime_seconds)}",
                mode="focus"
            )
            
        elif self.current_state == "paused":
            self.start_btn.setText("Resume")
            self.tray_play_action.setText("Resume")
            
            # Maintain previous displays but with paused flag
            if self.previous_state == "pre_focus":
                elapsed = self.settings["pre_focus_seconds"] - self.timer_seconds_left
                progress = elapsed / self.settings["pre_focus_seconds"] if self.settings["pre_focus_seconds"] > 0 else 0
                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=0.0,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text="Prep Paused",
                    mode="pre_focus",
                    paused=True
                )
            else: # focus
                elapsed = self.total_focus_seconds - self.timer_seconds_left
                progress = elapsed / self.total_focus_seconds if self.total_focus_seconds > 0 else 0
                checkpoint_limit = self.settings["notification_interval_minutes"] * 60
                checkpoint_elapsed = self.elapsed_focus_seconds % checkpoint_limit
                checkpoint_progress = checkpoint_elapsed / checkpoint_limit
                
                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=checkpoint_progress,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text="Focus Paused",
                    mode="focus",
                    paused=True
                )

    # --- CLOCK TICK & TIMER CONTROLS ---
    def on_clock_tick(self):
        if self.current_state == "paused" or self.current_state == "ready":
            return
            
        if self.current_state == "pre_focus":
            self.timer_seconds_left -= 1
            self.tip_cycle_seconds += 1
            
            # Rotate deep focus priming tip every 10 seconds
            if self.tip_cycle_seconds >= 10:
                self.update_prep_tip()
                self.tip_cycle_seconds = 0
                
            if self.timer_seconds_left <= 0:
                # Transition into main focus block
                logger.info("Pre-focus prep countdown completed. Starting focus block.")
                self.play_sound("notification.wav")
                self.show_windows_toast(
                    "Deep Focus Started", 
                    f"Let's work on: '{self.task_input.text().strip() or 'Deep Focus'}'"
                )
                self.start_focus_session()
            else:
                # Update countdown circular progress
                elapsed = self.settings["pre_focus_seconds"] - self.timer_seconds_left
                progress = elapsed / self.settings["pre_focus_seconds"] if self.settings["pre_focus_seconds"] > 0 else 0
                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=0.0,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text="Get Prepared",
                    mode="pre_focus"
                )
                
        elif self.current_state == "focus":
            self.timer_seconds_left -= 1
            self.elapsed_focus_seconds += 1
            
            # Periodic Checkpoints (e.g. 10 mins)
            checkpoint_limit = self.settings["notification_interval_minutes"] * 60
            if self.elapsed_focus_seconds % checkpoint_limit == 0:
                # Posture check alert!
                tip = random.choice(ERGO_TIPS)
                logger.info(f"Posture checkpoint chime triggered ({self.elapsed_focus_seconds // 60}m). Tip: '{tip}'")
                self.tip_content.setText(tip)
                self.play_sound("notification.wav")
                self.show_windows_toast("Ergonomic Check-in", tip)
                
            if self.timer_seconds_left <= 0:
                # Complete the 90-minute session!
                logger.info("Focus countdown complete!")
                self.play_sound("session_end.wav")
                task_name = self.task_input.text().strip() or "Deep Focus"
                self.show_windows_toast(
                    "Focus Block Complete!", 
                    f"Congratulations! You completed your session: '{task_name}'"
                )
                
                # Save session to history log
                self.session_tracker.add_focus_session(self.total_focus_seconds, task_name)
                logger.info(f"Saved session '{task_name}' of {self.total_focus_seconds}s to history.")
                self.update_stats_display()
                self.reset_timer()
            else:
                # Main UI Update
                elapsed = self.total_focus_seconds - self.timer_seconds_left
                progress = elapsed / self.total_focus_seconds if self.total_focus_seconds > 0 else 0
                
                checkpoint_elapsed = self.elapsed_focus_seconds % checkpoint_limit
                checkpoint_progress = checkpoint_elapsed / checkpoint_limit
                next_chime_seconds = checkpoint_limit - checkpoint_elapsed
                
                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=checkpoint_progress,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text=f"Chime in: {self.format_time(next_chime_seconds)}",
                    mode="focus"
                )

    def on_start_btn_clicked(self):
        logger.info(f"Start button clicked. Current state: {self.current_state}")
        if self.current_state == "ready":
            # Initiate Pre-Focus (60s Prep)
            self.current_state = "pre_focus"
            self.timer_seconds_left = self.settings["pre_focus_seconds"]
            self.tip_cycle_seconds = 0
            self.clock_timer.start(1000)
            logger.info(f"Transitioning to 'pre_focus' state. Prep timer duration: {self.timer_seconds_left} seconds.")
            
            # Start calming prep sound if background sounds are enabled
            bg_sound_choice = self.settings.get("bg_sound", "deep_focus")
            if bg_sound_choice != "off":
                self.play_bg_sound("calm")
                
            self.update_ui_state()
            
        elif self.current_state in ("pre_focus", "focus"):
            # Pause current timer
            self.previous_state = self.current_state
            self.current_state = "paused"
            logger.info(f"Timer paused. Pre-pause state: {self.previous_state}")
            self.pause_bg_sound()
            self.update_ui_state()
            
        elif self.current_state == "paused":
            # Resume previous timer
            self.current_state = self.previous_state
            logger.info(f"Timer resumed. Resuming into state: {self.current_state}")
            self.resume_bg_sound()
            self.update_ui_state()

    def start_focus_session(self):
        """Transitions into the deep focus countdown block."""
        self.current_state = "focus"
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.timer_seconds_left = self.total_focus_seconds
        self.elapsed_focus_seconds = 0
        task_name = self.task_input.text().strip() or "Deep Focus"
        logger.info(f"Transitioning to 'focus' state. Focus target task: '{task_name}'. Focus duration: {self.total_focus_seconds} seconds.")
        
        # Start selected background sound
        self.play_bg_sound(self.settings.get("bg_sound", "deep_focus"))
        
        # Display initial ergonomic advice
        self.tip_content.setText(random.choice(ERGO_TIPS))
        self.update_ui_state()

    def reset_timer(self):
        """Stops timers and restores ready state."""
        logger.info("Timer reset requested.")
        self.clock_timer.stop()
        self.stop_bg_sound()
        self.current_state = "ready"
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.timer_seconds_left = self.total_focus_seconds
        self.elapsed_focus_seconds = 0
        self.tip_cycle_seconds = 0
        self.task_input.setText("")
        logger.info("Timer reset complete. State is now 'ready'.")
        self.update_ui_state()

    # --- TIP SWITCHER ---
    def update_prep_tip(self):
        # Choose a random or cyclically selected focus prepping tip
        tip = random.choice(PRE_FOCUS_TIPS)
        self.tip_content.setText(tip)

    # --- AUDIO PIPELINE ---
    def cleanup_thread(self):
        if hasattr(self, 'audio_thread'):
            self.audio_thread.running = False
            self.audio_thread.join(timeout=1.0)

    def set_synth_sound(self, sound_key, volume, muted):
        if hasattr(self, 'audio_thread'):
            self.audio_thread.update_settings(sound_key, volume, muted)
        if hasattr(self, 'audio_data_buffer'):
            self.audio_data_buffer.clear()

    def push_audio(self):
        if self.out_device is None or self.audio_output.state() == QAudio.StoppedState:
            return
            
        if self.audio_output.state() == QAudio.SuspendedState:
            return
            
        bytes_free = self.audio_output.bytesFree()
        bytes_needed = (bytes_free // 4) * 4
        
        if bytes_needed <= 0:
            return
            
        # Pull chunks only as needed, maintaining a 40ms cushion (7056 bytes) to prevent underruns
        target_buffer_size = bytes_needed + 7056
        while len(self.audio_data_buffer) < target_buffer_size:
            try:
                chunk = self.audio_thread.queue.get_nowait()
                self.audio_data_buffer.extend(chunk)
            except queue.Empty:
                break
                
        # Write exactly what QAudioOutput needs up to what we have buffered
        bytes_to_write = min(len(self.audio_data_buffer), bytes_needed)
        if bytes_to_write > 0:
            data_to_write = self.audio_data_buffer[:bytes_to_write]
            del self.audio_data_buffer[:bytes_to_write]
            try:
                self.out_device.write(bytes(data_to_write))
            except Exception as e:
                logger.error(f"Error writing to audio output: {e}", exc_info=True)

    def play_bg_sound(self, sound_key):
        """Sets the active sound profile on the real-time synthesizer stream and sets the output volume."""
        try:
            vol = self.settings.get("bg_volume", 30)
            muted = self.settings.get("sound_muted", False)
            
            self.set_synth_sound(sound_key, vol, muted)
            self.audio_output.resume()
        except Exception as e:
            logger.error(f"Error playing background sound: {e}", exc_info=True)

    def pause_bg_sound(self):
        try:
            self.audio_output.suspend()
        except Exception as e:
            logger.error(f"Error pausing background sound: {e}", exc_info=True)

    def resume_bg_sound(self):
        try:
            vol = self.settings.get("bg_volume", 30)
            muted = self.settings.get("sound_muted", False)
            bg_sound_choice = self.settings.get("bg_sound", "deep_focus")
            
            current_sound_key = "off"
            if self.current_state == "focus":
                current_sound_key = bg_sound_choice
            elif self.current_state == "pre_focus":
                current_sound_key = "calm"
                
            self.set_synth_sound(current_sound_key, vol, muted)
            self.audio_output.resume()
        except Exception as e:
            logger.error(f"Error resuming background sound: {e}", exc_info=True)

    def stop_bg_sound(self):
        try:
            self.set_synth_sound("off", 0, True)
            self.audio_output.suspend()
        except Exception as e:
            logger.error(f"Error stopping background sound: {e}", exc_info=True)

    def play_sound(self, sound_file):
        if self.settings.get("sound_muted", False):
            return
        
        sound_path = os.path.join("resources", "sounds", sound_file)
        if os.path.exists(sound_path):
            try:
                self.chime_player.setMedia(QMediaContent(QUrl.fromLocalFile(os.path.abspath(sound_path))))
                self.chime_player.setVolume(70)
                self.chime_player.play()
            except Exception as e:
                logger.error(f"Error playing chime via QMediaPlayer: {e}", exc_info=True)
                if winsound is not None:
                    try:
                        winsound.PlaySound(sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    except Exception as ex:
                        logger.error(f"Winsound fallback failed: {ex}", exc_info=True)

    # --- TIMING FORMATTING ---
    @staticmethod
    def format_time(seconds):
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def update_stats_display(self):
        total_seconds = self.session_tracker.get_today_total_seconds()
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        self.stats_label.setText(f"{hours}h {minutes:02d}m")

    # --- SETTINGS DIALOG ACTIONS ---
    def toggle_settings_panel(self):
        if self.settings_panel.isHidden():
            # Load settings into widgets
            self.settings_panel.load_current_settings(self.settings)
            self.settings_panel.show()
            self.settings_panel.raise_()
        else:
            self.settings_panel.hide()

    def save_settings(self, new_settings):
        # Apply the new settings values
        self.settings.update(new_settings)
        self.settings_manager.save_settings(self.settings)
        logger.info(f"Settings updated and saved: {new_settings}")
        
        # Update session timer settings values
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.pre_focus_seconds_total = self.settings["pre_focus_seconds"]
        
        # If in ready state, reset timer bounds to match the new inputs
        if self.current_state == "ready":
            self.timer_seconds_left = self.total_focus_seconds
            self.progress_ring.set_data(
                progress=0.0,
                checkpoint_progress=0.0,
                time_text=self.format_time(self.total_focus_seconds),
                subtitle_text="Ready",
                mode="ready"
            )
        # If active, dynamically update background sound selection/volume!
        elif self.current_state == "focus":
            bg_sound_choice = self.settings.get("bg_sound", "deep_focus")
            self.play_bg_sound(bg_sound_choice)
        elif self.current_state == "pre_focus":
            # Keep playing calm prep sound but update volume
            self.play_bg_sound("calm")
            
        self.settings_panel.hide()
