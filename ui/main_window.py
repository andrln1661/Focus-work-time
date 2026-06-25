"""Module implementing the main window UI and orchestrating timers, state transitions, and audio streams."""

import os
import random
import logging
import threading
import subprocess
import queue
from enum import Enum
from typing import Optional, Union

from PyQt5.QtWidgets import (
    QMainWindow,
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QFrame,
    QGraphicsDropShadowEffect,
    QSystemTrayIcon,
    QMenu,
    QAction,
)
from PyQt5.QtCore import QTimer, Qt, QPoint, QUrl
from PyQt5.QtGui import (
    QIcon,
    QPixmap,
    QColor,
    QFont,
    QBrush,
    QPainter,
    QMouseEvent,
    QResizeEvent,
)
from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent, QAudioOutput, QAudio, QAudioFormat

try:
    import winsound
except ImportError:
    winsound = None

from core.settings_manager import SettingsManager, SettingsDict
from core.history_tracker import HistoryTracker
from core.sound_generator import ensure_sounds_generated
from core.audio_engine import AudioGeneratorThread, SoundChoice
from ui.circular_progress import CircularProgress
from ui.settings_overlay import SettingsOverlay
from ui.widgets import TitleBarButton

logger = logging.getLogger(__name__)

ERGO_TIPS: list[str] = [
    "Postural Oxygenation: Roll shoulders back and sit tall. Slouching cuts lung capacity by up to 30%, starving your brain of focus-essential oxygen.",
    "Eliminate Hidden Load: Tense muscles create 'invisible' cognitive load. Shift your position or stand for 10 seconds to save executive brain energy.",
    "Attention Restoration: Relax your eyes! Look 20 feet away for 20 seconds. Microbreaks prevent sensory saturation and restore working memory.",
    "Active Recovery: Perform an active movement break (stand or stretch). Active pauses reduce physical discomfort and reboot focus better than sitting still.",
    "Lower Body Circulation: Squeeze and contract your glutes for 10 seconds. Reactivating major muscles counteracts prolonged sitting stiffness.",
    "Prevent Neck Strain: Gently tilt your head side-to-side. Keeping the neck aligned reduces information-processing errors and visual fatigue.",
    "Ankle & Calf Pumps: Roll your ankles and stretch your calves. This activates the 'muscle pump' of the lower leg to improve venous return to the heart.",
]

PRE_FOCUS_TIPS: list[str] = [
    "Cognitive Capacity: Silence your phone and place it out of sight. A visible phone consumes brain resources even if turned off.",
    "Singular Objective: Define exactly ONE task. Multitasking drains your executive control and increases task error rates by 40%.",
    "Reduce Visual Clutter: Clear physical papers from your desk. Visual clutter competes for neural representation, limiting focus.",
    "Hydration Check-in: Prepare a glass of water. Just 1-2% dehydration impairs working memory, concentration, and psychomotor speed.",
    "Acoustic Flow: Put on focus music or brown noise. Consistent background frequencies shield the brain from sudden distracting sounds.",
    "Breathing Priming: Take 3 slow abdominal breaths. Deep exhalations trigger your parasympathetic nervous system to reduce work anxiety.",
]


class TimerState(Enum):
    """Categorical values representing the execution state of the countdown clock."""

    READY = "ready"
    PRE_FOCUS = "pre_focus"
    FOCUS = "focus"
    PAUSED = "paused"


class DeepFocusTimer(QMainWindow):
    """Main window component managing timer execution, states, tray icons, and sound loops."""

    def __init__(self) -> None:
        """Initialize the DeepFocusTimer window, load states, and start threads."""
        super().__init__()

        # Managers
        self.settings_manager: SettingsManager = SettingsManager()
        self.session_tracker: HistoryTracker = HistoryTracker()

        # Core State Configuration
        self.settings: SettingsDict = self.settings_manager.load_settings()

        # Audio pipelines initialization
        self.chime_player: QMediaPlayer = QMediaPlayer()

        # Real-time audio stream output setup (Push Mode)
        self.audio_format: QAudioFormat = QAudioFormat()
        self.audio_format.setSampleRate(44100)
        self.audio_format.setChannelCount(2)
        self.audio_format.setSampleSize(16)
        self.audio_format.setCodec("audio/pcm")
        self.audio_format.setByteOrder(QAudioFormat.LittleEndian)
        self.audio_format.setSampleType(QAudioFormat.SignedInt)

        self.audio_output: QAudioOutput = QAudioOutput(self.audio_format, self)
        # Set buffer size to about 160ms (4 chunks of 40ms) to prevent glitches
        self.audio_output.setBufferSize(7056 * 4)
        self.out_device: Optional[QWidget] = self.audio_output.start()

        self.synth_sample_rate: int = 44100
        self.audio_data_buffer: bytearray = bytearray()

        # Start background audio generator thread
        self.audio_thread: AudioGeneratorThread = AudioGeneratorThread(
            self.synth_sample_rate
        )
        self.audio_thread.start()

        # Clean up thread on exit
        QApplication.instance().aboutToQuit.connect(self.cleanup_thread)

        # Periodic timer (40ms) to push audio chunks into the QAudioOutput buffer
        self.audio_timer: QTimer = QTimer(self)
        self.audio_timer.timeout.connect(self.push_audio)
        self.audio_timer.start(40)

        # Auto-generate sound files if they are missing
        ensure_sounds_generated()

        self.current_state: TimerState = TimerState.READY
        self.previous_state: TimerState = TimerState.READY  # Useful when pausing/resuming

        # Timers
        self.total_focus_seconds: int = self.settings["focus_duration_minutes"] * 60
        self.pre_focus_seconds_total: int = self.settings["pre_focus_seconds"]

        self.timer_seconds_left: int = self.total_focus_seconds
        self.elapsed_focus_seconds: int = 0
        self.tip_cycle_seconds: int = 0

        # Dragging support
        self.drag_position: QPoint = QPoint()

        self.init_ui()
        self.setup_system_tray()

        # High-precision timer ticking every 1 second
        self.clock_timer: QTimer = QTimer(self)
        self.clock_timer.timeout.connect(self.on_clock_tick)

        # Suspend audio output initially since state is "ready"
        self.stop_bg_sound()

        self.update_ui_state()

    def init_ui(self) -> None:
        """Construct layouts, custom widgets, styling, and frame geometry."""
        # Frameless, transparent, always on top
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowSystemMenuHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(340, 550)

        # Outer Glowing Frame Container
        self.main_container: QFrame = QFrame(self)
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
        shadow: QGraphicsDropShadowEffect = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 4)
        self.main_container.setGraphicsEffect(shadow)

        # Layouts
        main_layout: QVBoxLayout = QVBoxLayout(self.main_container)
        main_layout.setContentsMargins(15, 10, 15, 15)
        main_layout.setSpacing(8)

        # --- TITLE BAR ---
        title_bar: QHBoxLayout = QHBoxLayout()

        # App Title
        title_label: QLabel = QLabel("DEEP FOCUS", self)
        title_label.setStyleSheet(
            "color: #6366F1; font-weight: 800; font-size: 11px; letter-spacing: 2px;"
        )
        title_bar.addWidget(title_label)
        title_bar.addStretch()

        # Mute toggle button
        self.mute_btn: TitleBarButton = TitleBarButton("🔊", self)
        self.mute_btn.setToolTip("Toggle sound notifications")
        self.mute_btn.clicked.connect(self.toggle_mute)
        title_bar.addWidget(self.mute_btn)

        # Pins (always on top toggle)
        self.pin_btn: TitleBarButton = TitleBarButton("📌", self)
        self.pin_btn.setToolTip("Toggle always on top")
        self.pin_btn.clicked.connect(self.toggle_always_on_top)
        title_bar.addWidget(self.pin_btn)

        # Minimize
        min_btn: TitleBarButton = TitleBarButton("─", self)
        min_btn.clicked.connect(self.showMinimized)
        title_bar.addWidget(min_btn)

        # Close
        close_btn: TitleBarButton = TitleBarButton("✕", self, hover_color="#EF4444")
        close_btn.clicked.connect(self.close)
        title_bar.addWidget(close_btn)

        main_layout.addLayout(title_bar)

        # --- TASK INPUT CARD ---
        task_layout: QVBoxLayout = QVBoxLayout()
        task_layout.setSpacing(4)

        self.task_label: QLabel = QLabel("What are you focusing on today?", self)
        self.task_label.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 600;")
        task_layout.addWidget(self.task_label)

        self.task_input: QLineEdit = QLineEdit(self)
        self.task_input.setPlaceholderText("Enter your primary objective...")
        task_layout.addWidget(self.task_input)

        main_layout.addLayout(task_layout)

        # --- CIRCULAR TIMER ---
        self.progress_ring: CircularProgress = CircularProgress(self)
        main_layout.addWidget(self.progress_ring, 0, Qt.AlignCenter)

        # --- TIP / ERGONOMIC BANNER ---
        self.tip_frame: QFrame = QFrame(self)
        self.tip_frame.setStyleSheet("""
            QFrame {
                background-color: transparent;
                border: none;
            }
        """)
        tip_layout: QVBoxLayout = QVBoxLayout(self.tip_frame)
        tip_layout.setContentsMargins(5, 0, 5, 0)
        tip_layout.setSpacing(4)

        self.tip_title: QLabel = QLabel("TIPS FOR FOCUS", self)
        self.tip_title.setStyleSheet(
            "color: #6366F1; font-weight: bold; font-size: 9px; letter-spacing: 1px;"
        )
        self.tip_title.setAlignment(Qt.AlignCenter)
        tip_layout.addWidget(self.tip_title)

        self.tip_content: QLabel = QLabel(
            "Enter a task and start the countdown to trigger focus preparation.", self
        )
        self.tip_content.setWordWrap(True)
        self.tip_content.setStyleSheet("color: #E2E8F0; font-size: 11px; line-height: 14px;")
        self.tip_content.setAlignment(Qt.AlignCenter)
        tip_layout.addWidget(self.tip_content)

        main_layout.addWidget(self.tip_frame)

        # --- BUTTON CONTROLS ROW ---
        controls_layout: QHBoxLayout = QHBoxLayout()
        controls_layout.setSpacing(10)

        self.start_btn: QPushButton = QPushButton("Start Focus", self)
        self.start_btn.setObjectName("StartBtn")
        self.start_btn.clicked.connect(self.on_start_btn_clicked)

        self.reset_btn: QPushButton = QPushButton("Reset", self)
        self.reset_btn.setObjectName("ResetBtn")
        self.reset_btn.clicked.connect(self.reset_timer)

        self.settings_btn: QPushButton = QPushButton("⚙", self)
        self.settings_btn.setObjectName("SettingsBtn")
        self.settings_btn.setToolTip("Adjust timings")
        self.settings_btn.clicked.connect(self.toggle_settings_panel)

        controls_layout.addWidget(self.start_btn, 3)
        controls_layout.addWidget(self.reset_btn, 1)
        controls_layout.addWidget(self.settings_btn, 0)

        main_layout.addLayout(controls_layout)

        # --- FOOTER STATS ---
        footer_layout: QHBoxLayout = QHBoxLayout()
        footer_layout.setContentsMargins(5, 5, 5, 0)

        # Decorative divider line
        divider: QFrame = QFrame(self)
        divider.setFrameShape(QFrame.HLine)
        divider.setFrameShadow(QFrame.Sunken)
        divider.setStyleSheet("background-color: #1E293B; max-height: 1px; border: none;")
        main_layout.addWidget(divider)

        footer_label: QLabel = QLabel("DAILY COMPLETED WORK", self)
        footer_label.setStyleSheet(
            "color: #475569; font-weight: bold; font-size: 9px; letter-spacing: 1px;"
        )
        footer_layout.addWidget(footer_label)
        footer_layout.addStretch()

        self.stats_label: QLabel = QLabel("0h 00m", self)
        self.stats_label.setStyleSheet("color: #F8FAFC; font-weight: bold; font-size: 11px;")
        footer_layout.addWidget(self.stats_label)

        main_layout.addLayout(footer_layout)

        # Load settings overlays
        self.settings_panel: SettingsOverlay = SettingsOverlay(
            self.main_container, self.save_settings, self.toggle_settings_panel
        )
        self.settings_panel.hide()

        # Sync pinned status and update total today
        self.update_always_on_top(self.settings.get("always_on_top", True))
        self.update_mute_style(self.settings.get("sound_muted", False))
        self.update_stats_display()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Record the click position on dragging click.

        Args:
            event (QMouseEvent): The PyQt mouse click event parameters.
        """
        if event.button() == Qt.LeftButton:
            self.drag_position = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Relocate coordinates on window drag.

        Args:
            event (QMouseEvent): The PyQt mouse movement event parameters.
        """
        if event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self.drag_position)
            event.accept()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Handle dimensions scaling.

        Args:
            event (QResizeEvent): Resize geometry change metadata.
        """
        super().resizeEvent(event)
        self.settings_panel.setGeometry(0, 0, self.main_container.width(), self.main_container.height())

    def setup_system_tray(self) -> None:
        """Construct custom icons and system tray contextual actions."""
        self.tray_icon: QSystemTrayIcon = QSystemTrayIcon(self)

        # Create dynamic tray icon
        pixmap: QPixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter: QPainter = QPainter(pixmap)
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
        tray_menu: QMenu = QMenu()
        restore_action: QAction = QAction("Open Timer", self)
        restore_action.triggered.connect(self.showNormal)
        tray_menu.addAction(restore_action)

        self.tray_play_action: QAction = QAction("Pause Focus", self)
        self.tray_play_action.triggered.connect(self.on_start_btn_clicked)
        tray_menu.addAction(self.tray_play_action)

        tray_menu.addSeparator()

        quit_action: QAction = QAction("Exit", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

        # Open main window on tray double-click
        self.tray_icon.activated.connect(self.on_tray_activated)

    def on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """Trigger main view visibility state updates.

        Args:
            reason (QSystemTrayIcon.ActivationReason): Tray activation trigger source.
        """
        if reason == QSystemTrayIcon.DoubleClick:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def show_windows_toast(self, title: str, message: str) -> None:
        """Send a silent native Windows toast notification in a background thread.

        Args:
            title (str): Header text of the notification.
            message (str): Body description text of the notification.
        """
        # Escape single quotes for PowerShell
        title_esc: str = title.replace("'", "''")
        message_esc: str = message.replace("'", "''")

        ps_code: str = f"""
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

        def run_toast() -> None:
            try:
                # Run PowerShell silently as a subprocess to spawn the notification without native beep sound
                subprocess.run(
                    ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_code],
                    capture_output=True,
                    check=True,
                )
                logger.info(
                    f"Silent Windows toast notification sent successfully: '{title}' - '{message}'"
                )
            except subprocess.SubprocessError as e:
                logger.error(f"PowerShell silent toast subprocess failed: {e}")
                # Fallback to standard tray icon showMessage if PowerShell fails (called on GUI thread)
                QTimer.singleShot(0, lambda: self.show_fallback_tray_message(title, message))
            except OSError as e:
                logger.error(f"OS error dispatching toast subprocess: {e}")
                QTimer.singleShot(0, lambda: self.show_fallback_tray_message(title, message))

        threading.Thread(target=run_toast, daemon=True, name="ToastThread").start()

    def show_fallback_tray_message(self, title: str, message: str) -> None:
        """Trigger standard system tray fallback message bubbles.

        Args:
            title (str): Header title of the bubble window.
            message (str): Body description text inside the bubble window.
        """
        if self.tray_icon.isVisible():
            self.tray_icon.showMessage(title, message, QSystemTrayIcon.Information, 7000)

    def toggle_mute(self) -> None:
        """Toggle audio notification mute setting and update active sound generator state."""
        is_muted: bool = not self.settings.get("sound_muted", False)
        self.settings["sound_muted"] = is_muted
        self.settings_manager.save_settings(self.settings)
        self.update_mute_style(is_muted)

        # Dynamically mute/unmute the active background sound
        vol: int = self.settings.get("bg_volume", 30)
        sound_choice: str = SoundChoice.OFF.value
        if self.current_state == TimerState.FOCUS:
            sound_choice = self.settings.get("bg_sound", SoundChoice.DEEP_FOCUS.value)
        elif self.current_state == TimerState.PRE_FOCUS:
            sound_choice = SoundChoice.CALM.value

        self.set_synth_sound(sound_choice, vol, is_muted)
        logger.info(f"Mute toggled. Sound is now: {'muted' if is_muted else 'unmuted'}")

    def update_mute_style(self, is_muted: bool) -> None:
        """Update the icon representation on the mute title bar widget.

        Args:
            is_muted (bool): Flag indicating if sound outputs are currently muted.
        """
        self.mute_btn.setText("🔇" if is_muted else "🔊")
        self.mute_btn.setToolTip("Unmute chimes" if is_muted else "Mute chimes")

    def toggle_always_on_top(self) -> None:
        """Toggle the WindowStaysOnTopHint widget flag status dynamically."""
        is_pinned: bool = not self.settings.get("always_on_top", True)
        self.settings["always_on_top"] = is_pinned
        self.settings_manager.save_settings(self.settings)
        logger.info(f"Always-on-top toggled. Pinned state: {is_pinned}")
        self.update_always_on_top(is_pinned)

    def update_always_on_top(self, enabled: bool) -> None:
        """Update top level window hints and repaint the widget frame.

        Args:
            enabled (bool): Flag indicating if always-on-top behavior is active.
        """
        self.pin_btn.setText("📍" if enabled else "📌")
        self.pin_btn.setProperty("pinned", "true" if enabled else "false")
        self.pin_btn.style().unpolish(self.pin_btn)
        self.pin_btn.style().polish(self.pin_btn)

        # Dynamically set flags and show/hide window to refresh OS hooks
        pos: QPoint = self.pos()
        if enabled:
            self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowStaysOnTopHint)
        self.show()
        self.move(pos)

    def update_ui_state(self) -> None:
        """Coordinate layouts, inputs, progress bars, and labels according to Current State."""
        # Enable QStyle sheets to re-evaluate properties
        self.start_btn.setProperty("mode", self.current_state.value)
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)

        if self.current_state == TimerState.READY:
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
                mode="ready",
            )

        elif self.current_state == TimerState.PRE_FOCUS:
            self.task_input.setEnabled(False)
            self.start_btn.setText("Pause Prep")
            self.tray_play_action.setText("Pause Prep")
            self.tip_title.setText("FOCUS PRIMING TIP")
            # Set the first prep tip immediately
            self.update_prep_tip()

            elapsed: int = self.settings["pre_focus_seconds"] - self.timer_seconds_left
            progress: float = (
                elapsed / self.settings["pre_focus_seconds"]
                if self.settings["pre_focus_seconds"] > 0
                else 0.0
            )
            self.progress_ring.set_data(
                progress=progress,
                checkpoint_progress=0.0,
                time_text=self.format_time(self.timer_seconds_left),
                subtitle_text="Get Prepared",
                mode="pre_focus",
            )

        elif self.current_state == TimerState.FOCUS:
            self.task_input.setEnabled(False)
            task_desc: str = self.task_input.text().strip() or "Deep Focus"
            self.task_label.setText("CURRENT TARGET:")
            self.task_input.setText(task_desc)

            self.start_btn.setText("Pause")
            self.tray_play_action.setText("Pause Focus")
            self.tip_title.setText("POSTURE CHECK-IN")

            # Progress Calculations
            elapsed = self.total_focus_seconds - self.timer_seconds_left
            progress = (
                elapsed / self.total_focus_seconds if self.total_focus_seconds > 0 else 0.0
            )

            # 10-minute (or customized interval) sub-timer calculations
            checkpoint_limit: int = self.settings["notification_interval_minutes"] * 60
            checkpoint_elapsed: int = self.elapsed_focus_seconds % checkpoint_limit
            checkpoint_progress: float = checkpoint_elapsed / checkpoint_limit

            # Calculate time to next chime
            next_chime_seconds: int = checkpoint_limit - checkpoint_elapsed

            self.progress_ring.set_data(
                progress=progress,
                checkpoint_progress=checkpoint_progress,
                time_text=self.format_time(self.timer_seconds_left),
                subtitle_text=f"Chime in: {self.format_time(next_chime_seconds)}",
                mode="focus",
            )

        elif self.current_state == TimerState.PAUSED:
            self.start_btn.setText("Resume")
            self.tray_play_action.setText("Resume")

            # Maintain previous displays but with paused flag
            if self.previous_state == TimerState.PRE_FOCUS:
                elapsed = self.settings["pre_focus_seconds"] - self.timer_seconds_left
                progress = (
                    elapsed / self.settings["pre_focus_seconds"]
                    if self.settings["pre_focus_seconds"] > 0
                    else 0.0
                )
                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=0.0,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text="Prep Paused",
                    mode="pre_focus",
                    paused=True,
                )
            else:  # focus
                elapsed = self.total_focus_seconds - self.timer_seconds_left
                progress = (
                    elapsed / self.total_focus_seconds if self.total_focus_seconds > 0 else 0.0
                )
                checkpoint_limit = self.settings["notification_interval_minutes"] * 60
                checkpoint_elapsed = self.elapsed_focus_seconds % checkpoint_limit
                checkpoint_progress = checkpoint_elapsed / checkpoint_limit

                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=checkpoint_progress,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text="Focus Paused",
                    mode="focus",
                    paused=True,
                )

    def on_clock_tick(self) -> None:
        """Handle 1-second clock ticks, computing checkpoints and decrementing values."""
        if self.current_state in (TimerState.PAUSED, TimerState.READY):
            return

        if self.current_state == TimerState.PRE_FOCUS:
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
                    f"Let's work on: '{self.task_input.text().strip() or 'Deep Focus'}'",
                )
                self.start_focus_session()
            else:
                # Update countdown circular progress
                elapsed: int = self.settings["pre_focus_seconds"] - self.timer_seconds_left
                progress: float = (
                    elapsed / self.settings["pre_focus_seconds"]
                    if self.settings["pre_focus_seconds"] > 0
                    else 0.0
                )
                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=0.0,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text="Get Prepared",
                    mode="pre_focus",
                )

        elif self.current_state == TimerState.FOCUS:
            self.timer_seconds_left -= 1
            self.elapsed_focus_seconds += 1

            # Periodic Checkpoints (e.g. 10 mins)
            checkpoint_limit: int = self.settings["notification_interval_minutes"] * 60
            if self.elapsed_focus_seconds % checkpoint_limit == 0:
                # Posture check alert!
                tip: str = random.choice(ERGO_TIPS)
                logger.info(
                    f"Posture checkpoint chime triggered ({self.elapsed_focus_seconds // 60}m). Tip: '{tip}'"
                )
                self.tip_content.setText(tip)
                self.play_sound("notification.wav")
                self.show_windows_toast("Ergonomic Check-in", tip)

            if self.timer_seconds_left <= 0:
                # Complete the 90-minute session!
                logger.info("Focus countdown complete!")
                self.play_sound("session_end.wav")
                task_name: str = self.task_input.text().strip() or "Deep Focus"
                self.show_windows_toast(
                    "Focus Block Complete!",
                    f"Congratulations! You completed your session: '{task_name}'",
                )

                # Save session to history log
                self.session_tracker.add_focus_session(self.total_focus_seconds, task_name)
                logger.info(
                    f"Saved session '{task_name}' of {self.total_focus_seconds}s to history."
                )
                self.update_stats_display()
                self.reset_timer()
            else:
                # Main UI Update
                elapsed = self.total_focus_seconds - self.timer_seconds_left
                progress = (
                    elapsed / self.total_focus_seconds if self.total_focus_seconds > 0 else 0.0
                )

                checkpoint_elapsed: int = self.elapsed_focus_seconds % checkpoint_limit
                checkpoint_progress: float = checkpoint_elapsed / checkpoint_limit
                next_chime_seconds: int = checkpoint_limit - checkpoint_elapsed

                self.progress_ring.set_data(
                    progress=progress,
                    checkpoint_progress=checkpoint_progress,
                    time_text=self.format_time(self.timer_seconds_left),
                    subtitle_text=f"Chime in: {self.format_time(next_chime_seconds)}",
                    mode="focus",
                )

    def on_start_btn_clicked(self) -> None:
        """Handle clicking start/pause/resume states and start sound synthesizers."""
        logger.info(f"Start button clicked. Current state: {self.current_state.value}")
        if self.current_state == TimerState.READY:
            # Initiate Pre-Focus (60s Prep)
            self.current_state = TimerState.PRE_FOCUS
            self.timer_seconds_left = self.settings["pre_focus_seconds"]
            self.tip_cycle_seconds = 0
            self.clock_timer.start(1000)
            logger.info(
                f"Transitioning to 'pre_focus' state. Prep timer duration: {self.timer_seconds_left} seconds."
            )

            # Start calming prep sound if background sounds are enabled
            bg_sound_choice: str = self.settings.get("bg_sound", SoundChoice.DEEP_FOCUS.value)
            if bg_sound_choice != SoundChoice.OFF.value:
                self.play_bg_sound(SoundChoice.CALM.value)

            self.update_ui_state()

        elif self.current_state in (TimerState.PRE_FOCUS, TimerState.FOCUS):
            # Pause current timer
            self.previous_state = self.current_state
            self.current_state = TimerState.PAUSED
            logger.info(f"Timer paused. Pre-pause state: {self.previous_state.value}")
            self.pause_bg_sound()
            self.update_ui_state()

        elif self.current_state == TimerState.PAUSED:
            # Resume previous timer
            self.current_state = self.previous_state
            logger.info(f"Timer resumed. Resuming into state: {self.current_state.value}")
            self.resume_bg_sound()
            self.update_ui_state()

    def start_focus_session(self) -> None:
        """Transition into the deep focus countdown block."""
        self.current_state = TimerState.FOCUS
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.timer_seconds_left = self.total_focus_seconds
        self.elapsed_focus_seconds = 0
        task_name: str = self.task_input.text().strip() or "Deep Focus"
        logger.info(
            f"Transitioning to 'focus' state. Focus target task: '{task_name}'. Focus duration: {self.total_focus_seconds} seconds."
        )

        # Start selected background sound
        self.play_bg_sound(self.settings.get("bg_sound", SoundChoice.DEEP_FOCUS.value))

        # Display initial ergonomic advice
        self.tip_content.setText(random.choice(ERGO_TIPS))
        self.update_ui_state()

    def reset_timer(self) -> None:
        """Stop running clocks, halt background tracks, and revert window state to READY."""
        logger.info("Timer reset requested.")
        self.clock_timer.stop()
        self.stop_bg_sound()
        self.current_state = TimerState.READY
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.timer_seconds_left = self.total_focus_seconds
        self.elapsed_focus_seconds = 0
        self.tip_cycle_seconds = 0
        self.task_input.setText("")
        logger.info("Timer reset complete. State is now 'ready'.")
        self.update_ui_state()

    def update_prep_tip(self) -> None:
        """Apply a randomly selected preparation tip to the details card."""
        tip: str = random.choice(PRE_FOCUS_TIPS)
        self.tip_content.setText(tip)

    def cleanup_thread(self) -> None:
        """Instruct the sound generator daemon thread to stop on window exit."""
        if hasattr(self, "audio_thread"):
            self.audio_thread.running = False
            self.audio_thread.join(timeout=1.0)

    def set_synth_sound(self, sound_key: str, volume: int, muted: bool) -> None:
        """Pass new settings attributes down to the synthesis audio generator.

        Args:
            sound_key (str): Chosen SoundChoice key string.
            volume (int): Target speaker volume.
            muted (bool): Whether audio stream should bypass output buffers.
        """
        if hasattr(self, "audio_thread"):
            self.audio_thread.update_settings(sound_key, volume, muted)
        if hasattr(self, "audio_data_buffer"):
            self.audio_data_buffer.clear()

    def push_audio(self) -> None:
        """Extract synthesis frames from background buffer queues and push to QAudioOutput."""
        if self.out_device is None or self.audio_output.state() == QAudio.StoppedState:
            return

        if self.audio_output.state() == QAudio.SuspendedState:
            return

        bytes_free: int = self.audio_output.bytesFree()
        bytes_needed: int = (bytes_free // 4) * 4

        if bytes_needed <= 0:
            return

        # Pull chunks only as needed, maintaining a 40ms cushion (7056 bytes) to prevent underruns
        target_buffer_size: int = bytes_needed + 7056
        while len(self.audio_data_buffer) < target_buffer_size:
            try:
                chunk: bytes = self.audio_thread.queue.get_nowait()
                self.audio_data_buffer.extend(chunk)
            except queue.Empty:
                break

        # Write exactly what QAudioOutput needs up to what we have buffered
        bytes_to_write: int = min(len(self.audio_data_buffer), bytes_needed)
        if bytes_to_write > 0:
            data_to_write: bytearray = self.audio_data_buffer[:bytes_to_write]
            del self.audio_data_buffer[:bytes_to_write]
            try:
                self.out_device.write(bytes(data_to_write))
            except OSError as e:
                logger.error(f"OS write error to Qt audio output: {e}", exc_info=True)

    def play_bg_sound(self, sound_key: str) -> None:
        """Initiate procedural synthesizer playback parameters.

        Args:
            sound_key (str): Chosen SoundChoice settings preset key.
        """
        try:
            vol: int = self.settings.get("bg_volume", 30)
            muted: bool = self.settings.get("sound_muted", False)

            self.set_synth_sound(sound_key, vol, muted)
            self.audio_output.resume()
        except OSError as e:
            logger.error(f"OS error playing background sound: {e}", exc_info=True)

    def pause_bg_sound(self) -> None:
        """Halt real-time background synthesizer thread feeds."""
        try:
            self.audio_output.suspend()
        except OSError as e:
            logger.error(f"OS error pausing background sound: {e}", exc_info=True)

    def resume_bg_sound(self) -> None:
        """Restore audio synthesis playback thread loops."""
        try:
            vol: int = self.settings.get("bg_volume", 30)
            muted: bool = self.settings.get("sound_muted", False)
            bg_sound_choice: str = self.settings.get("bg_sound", SoundChoice.DEEP_FOCUS.value)

            current_sound_key: str = SoundChoice.OFF.value
            if self.current_state == TimerState.FOCUS:
                current_sound_key = bg_sound_choice
            elif self.current_state == TimerState.PRE_FOCUS:
                current_sound_key = SoundChoice.CALM.value

            self.set_synth_sound(current_sound_key, vol, muted)
            self.audio_output.resume()
        except OSError as e:
            logger.error(f"OS error resuming background sound: {e}", exc_info=True)

    def stop_bg_sound(self) -> None:
        """Shut down synthesizer processes and freeze audio streams."""
        try:
            self.set_synth_sound(SoundChoice.OFF.value, 0, True)
            self.audio_output.suspend()
        except OSError as e:
            logger.error(f"OS error stopping background sound: {e}", exc_info=True)

    def play_sound(self, sound_file: str) -> None:
        """Play a static chime WAV file using QMediaPlayer (falls back to winsound).

        Args:
            sound_file (str): Filename of target WAV chime.
        """
        if self.settings.get("sound_muted", False):
            return

        sound_path: str = os.path.join("resources", "sounds", sound_file)
        if os.path.exists(sound_path):
            try:
                self.chime_player.setMedia(
                    QMediaContent(QUrl.fromLocalFile(os.path.abspath(sound_path)))
                )
                self.chime_player.setVolume(70)
                self.chime_player.play()
            except RuntimeError as e:
                logger.error(f"Runtime error playing chime via QMediaPlayer: {e}", exc_info=True)
                if winsound is not None:
                    try:
                        winsound.PlaySound(
                            sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC
                        )
                    except RuntimeError as ex:
                        logger.error(f"Winsound fallback runtime failed: {ex}", exc_info=True)
                    except OSError as ex:
                        logger.error(f"Winsound fallback OS error: {ex}", exc_info=True)
            except OSError as e:
                logger.error(f"OS error playing chime via QMediaPlayer: {e}", exc_info=True)
                if winsound is not None:
                    try:
                        winsound.PlaySound(
                            sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC
                        )
                    except RuntimeError as ex:
                        logger.error(f"Winsound fallback runtime failed: {ex}", exc_info=True)
                    except OSError as ex:
                        logger.error(f"Winsound fallback OS error: {ex}", exc_info=True)

    @staticmethod
    def format_time(seconds: Union[int, float]) -> str:
        """Format an integer second count into MM:SS format.

        Args:
            seconds (Union[int, float]): Seconds to format.

        Returns:
            str: The formatted time string.
        """
        minutes: int = int(seconds // 60)
        secs: int = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def update_stats_display(self) -> None:
        """Recalculate cumulative focus seconds completed today and repaint footer fields."""
        total_seconds: int = self.session_tracker.get_today_total_seconds()
        hours: int = total_seconds // 3600
        minutes: int = (total_seconds % 3600) // 60
        self.stats_label.setText(f"{hours}h {minutes:02d}m")

    def toggle_settings_panel(self) -> None:
        """Trigger overlay settings panels visibility states."""
        if self.settings_panel.isHidden():
            # Load settings into widgets
            self.settings_panel.load_current_settings(self.settings)
            self.settings_panel.show()
            self.settings_panel.raise_()
        else:
            self.settings_panel.hide()

    def save_settings(self, new_settings: SettingsDict) -> None:
        """Apply fresh user settings configurations, rewrite JSON file, and restart timers.

        Args:
            new_settings (SettingsDict): Bundled modified user configurations.
        """
        # Apply the new settings values
        self.settings.update(new_settings)
        self.settings_manager.save_settings(self.settings)
        logger.info(f"Settings updated and saved: {new_settings}")

        # Update session timer settings values
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.pre_focus_seconds_total = self.settings["pre_focus_seconds"]

        # If in ready state, reset timer bounds to match the new inputs
        if self.current_state == TimerState.READY:
            self.timer_seconds_left = self.total_focus_seconds
            self.progress_ring.set_data(
                progress=0.0,
                checkpoint_progress=0.0,
                time_text=self.format_time(self.total_focus_seconds),
                subtitle_text="Ready",
                mode="ready",
            )
        # If active, dynamically update background sound selection/volume!
        elif self.current_state == TimerState.FOCUS:
            bg_sound_choice: str = self.settings.get("bg_sound", SoundChoice.DEEP_FOCUS.value)
            self.play_bg_sound(bg_sound_choice)
        elif self.current_state == TimerState.PRE_FOCUS:
            # Keep playing calm prep sound but update volume
            self.play_bg_sound(SoundChoice.CALM.value)

        self.settings_panel.hide()
