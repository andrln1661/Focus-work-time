import sys
import os
import random
import math
import struct
import threading
import queue
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QLabel, QLineEdit, QPushButton, QSpinBox, QFrame, QSystemTrayIcon, 
    QMenu, QAction, QGraphicsDropShadowEffect, QComboBox, QSlider
)
from PyQt5.QtCore import QTimer, Qt, QPoint, QRectF, QUrl
from PyQt5.QtGui import QIcon, QPixmap, QColor, QPainter, QFont, QPen, QBrush
from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent, QAudioOutput, QAudioFormat, QAudio

import tracker
from circular_progress import CircularProgress

# Sound helper using Windows standard library
try:
    import winsound
except ImportError:
    winsound = None

class AudioGeneratorThread(threading.Thread):
    """
    Background thread that synthesizes binaural beats and brown noise.
    Decoupled from the GUI thread to ensure smooth and glitch-free audio playback.
    Procedurally generates musical ambient chord pads with glides and LFO modulations.
    """
    def __init__(self, sample_rate=44100):
        super().__init__()
        self.sample_rate = sample_rate
        self.daemon = True
        self.running = True
        
        # Thread-safe queue for buffered audio chunks
        # 15 chunks of 40ms = 600ms of buffer
        self.queue = queue.Queue(maxsize=15)
        
        # Shared Audio States
        self.sound_key = "off"
        self.volume = 30
        self.muted = False
        self.state_lock = threading.Lock()
        
    def update_settings(self, sound_key, volume, muted):
        with self.state_lock:
            self.sound_key = sound_key
            self.volume = volume
            self.muted = muted
            
            # Clear the queue on settings change to react instantly
            try:
                while not self.queue.empty():
                    self.queue.get_nowait()
            except queue.Empty:
                pass

    def run(self):
        # Pre-generate spacious stereo brown noise buffers (10 seconds each)
        # Done in the background thread to avoid blocking application startup.
        noise_buffer_size = 441000
        noise_buffer_left = []
        noise_buffer_right = []
        
        curr_l, curr_r = 0.0, 0.0
        random_f = random.random
        for _ in range(noise_buffer_size):
            rl = random_f() * 2.0 - 1.0
            rr = random_f() * 2.0 - 1.0
            # Higher leak coefficient (0.997) and lower scale (0.003) for extremely smooth brown noise (no high frequency crackle!)
            curr_l = 0.997 * curr_l + 0.003 * rl
            curr_r = 0.997 * curr_r + 0.003 * rr
            # Scale it up by 12.0 to restore the dynamic range
            noise_buffer_left.append(curr_l * 12.0)
            noise_buffer_right.append(curr_r * 12.0)
            
        # Smooth the loop boundary of the noise buffers to prevent any loop clicks (fade length: 1.0s = 44100 samples)
        fade_len = 44100
        for i in range(fade_len):
            alpha = i / fade_len
            idx_from_end = noise_buffer_size - fade_len + i
            noise_buffer_left[idx_from_end] = (1.0 - alpha) * noise_buffer_left[idx_from_end] + alpha * noise_buffer_left[i]
            noise_buffer_right[idx_from_end] = (1.0 - alpha) * noise_buffer_right[idx_from_end] + alpha * noise_buffer_right[i]
            
        noise_index = 0
        
        # 4 oscillator voices phases
        phases_l = [0.0, 0.0, 0.0, 0.0]
        phases_r = [0.0, 0.0, 0.0, 0.0]
        
        # Current active frequencies (for smooth gliding)
        current_freqs_l = [0.0, 0.0, 0.0, 0.0]
        current_freqs_r = [0.0, 0.0, 0.0, 0.0]
        
        # Target frequencies
        target_freqs_l = [0.0, 0.0, 0.0, 0.0]
        target_freqs_r = [0.0, 0.0, 0.0, 0.0]
        
        # 40ms chunk size
        chunk_samples = int(self.sample_rate * 0.04)
        num_bytes = chunk_samples * 4
        
        # Musical chord progressions (roots and harmonies)
        progressions = {
            "deep_focus": [
                (65.41, 98.00, 155.56, 233.08),  # Cm9 pad (C2, G2, Eb3, Bb3)
                (55.00, 77.78, 130.81, 196.00),  # Abmaj7 pad (Ab1, Eb2, C3, G3)
                (87.31, 130.81, 207.65, 311.13), # Fm9 pad (F2, C3, Ab3, Eb4)
            ],
            "energize": [
                (87.31, 110.00, 130.81, 164.81),  # Fmaj7 bright pad (F2, A2, C3, E3)
                (98.00, 123.47, 146.83, 185.00),  # Gmaj7 bright pad (G2, B2, D3, F#3)
                (110.00, 138.61, 164.81, 207.65), # Amaj7 bright pad (A2, C#3, E3, G#3)
                (82.41, 103.83, 123.47, 164.81),  # E7 active pad (E2, G#2, B2, E3)
            ],
            "calm": [
                (65.41, 130.81, 164.81, 246.94),  # Cmaj7 meditative (C2, C3, E3, B3)
                (87.31, 174.61, 220.00, 329.63),  # Fmaj7 meditative (F2, F3, A3, E4)
                (98.00, 196.00, 246.94, 369.99),  # Gmaj7 meditative (G2, G3, B3, F#4)
            ]
        }
        
        # Binaural offsets (beat frequencies)
        beat_offsets = {
            "deep_focus": 40.0,
            "energize": 15.0,
            "calm": 8.0,
            "brown_noise": 0.0,
            "off": 0.0
        }
        
        chord_timer = 0.0
        chord_index = 0
        beat_timer = 0.0
        
        sin = math.sin
        pi = math.pi
        struct_pack = struct.pack
        
        # LFO phase for modulation
        lfo_phase = 0.0
        tremolo_phase = 0.0
        filter_phase = 0.0
        
        while self.running:
            with self.state_lock:
                sound_key = self.sound_key
                volume = self.volume
                muted = self.muted
                
            if sound_key == "off" or muted or volume <= 0:
                # Reset frequencies when stopped to start instantly on next run without slides
                current_freqs_l = [0.0, 0.0, 0.0, 0.0]
                current_freqs_r = [0.0, 0.0, 0.0, 0.0]
                target_freqs_l = [0.0, 0.0, 0.0, 0.0]
                target_freqs_r = [0.0, 0.0, 0.0, 0.0]
                chord_timer = 0.0
                chord_index = 0
                beat_timer = 0.0
                
                # Generate silence chunk to keep the queue full and avoid underruns on device.
                silence_chunk = b'\x00' * num_bytes
                try:
                    self.queue.put(silence_chunk, timeout=0.1)
                except queue.Full:
                    import time
                    time.sleep(0.01)
                continue
                
            # If we have a chord progression, get active chord target freqs
            if sound_key in progressions:
                prog = progressions[sound_key]
                offset = beat_offsets.get(sound_key, 0.0)
                
                # Advance chord progression every 12 seconds
                chord_timer += 0.04
                if chord_timer >= 12.0:
                    chord_timer = 0.0
                    chord_index = (chord_index + 1) % len(prog)
                    
                target_chord = prog[chord_index]
                for i in range(4):
                    target_freqs_l[i] = target_chord[i]
                    target_freqs_r[i] = target_chord[i] + offset
            else:
                # Pure Brown Noise or other static sound (no carrier beats)
                target_freqs_l = [0.0, 0.0, 0.0, 0.0]
                target_freqs_r = [0.0, 0.0, 0.0, 0.0]
                
            # Smooth frequency gliding (Portamento)
            for i in range(4):
                if target_freqs_l[i] > 0:
                    if current_freqs_l[i] == 0.0:
                        current_freqs_l[i] = target_freqs_l[i]
                        current_freqs_r[i] = target_freqs_r[i]
                    else:
                        current_freqs_l[i] += 0.03 * (target_freqs_l[i] - current_freqs_l[i])
                        current_freqs_r[i] += 0.03 * (target_freqs_r[i] - current_freqs_r[i])
                else:
                    current_freqs_l[i] = 0.0
                    current_freqs_r[i] = 0.0
                    
            vol_scale = volume / 100.0
            
            # Setup mix values and LFO modulation styles per sound key
            if sound_key == "deep_focus":
                synth_beat_mix = 0.40
                synth_noise_mix = 0.60
                
                # Slow deep space breathing LFO (0.05 Hz)
                lfo_phase += 2 * pi * 0.05 / self.sample_rate
                swell = 0.85 + 0.15 * sin(lfo_phase)
                
                # Sweep the amplitudes of the voices to create texture (filter sweep style)
                filter_phase += 2 * pi * 0.02 / self.sample_rate
                sweep = 0.5 + 0.5 * sin(filter_phase)
                mod_left_amp = [swell * 0.40, swell * 0.25 * sweep, swell * 0.20 * (1.0 - sweep), swell * 0.15 * sweep]
                mod_right_amp = mod_left_amp
                
            elif sound_key == "energize":
                synth_beat_mix = 0.45
                synth_noise_mix = 0.45  # Leave 10% headroom for lofi drum beats!
                
                # Rhythmic Rhodes tremolo/vibrato (4.5 Hz)
                tremolo_phase += 2 * pi * 4.5 / self.sample_rate
                tremolo = 0.82 + 0.18 * sin(tremolo_phase)
                mod_left_amp = [tremolo * 0.35, tremolo * 0.25, tremolo * 0.22, tremolo * 0.18]
                mod_right_amp = mod_left_amp
                
            elif sound_key == "calm":
                synth_beat_mix = 0.35
                synth_noise_mix = 0.65
                # Slow meditative LFO (0.08 Hz)
                lfo_phase += 2 * pi * 0.08 / self.sample_rate
                swell = 0.75 + 0.25 * sin(lfo_phase)
                mod_left_amp = [swell * 0.40, swell * 0.25, swell * 0.20, swell * 0.15]
                mod_right_amp = mod_left_amp
                
            else: # brown_noise
                synth_beat_mix = 0.0
                synth_noise_mix = 1.0
                mod_left_amp = [0.0, 0.0, 0.0, 0.0]
                mod_right_amp = [0.0, 0.0, 0.0, 0.0]
                
            packed_samples = [0] * (chunk_samples * 2)
            idx = 0
            
            # Local copies of loop variables for speed optimization
            f1_l, f2_l, f3_l, f4_l = current_freqs_l
            f1_r, f2_r, f3_r, f4_r = current_freqs_r
            
            step1_l = 2 * pi * f1_l / self.sample_rate
            step2_l = 2 * pi * f2_l / self.sample_rate
            step3_l = 2 * pi * f3_l / self.sample_rate
            step4_l = 2 * pi * f4_l / self.sample_rate
            
            step1_r = 2 * pi * f1_r / self.sample_rate
            step2_r = 2 * pi * f2_r / self.sample_rate
            step3_r = 2 * pi * f3_r / self.sample_rate
            step4_r = 2 * pi * f4_r / self.sample_rate
            
            p1_l, p2_l, p3_l, p4_l = phases_l
            p1_r, p2_r, p3_r, p4_r = phases_r
            
            a1_l, a2_l, a3_l, a4_l = mod_left_amp
            a1_r, a2_r, a3_r, a4_r = mod_right_amp
            
            for _ in range(chunk_samples):
                p1_l = (p1_l + step1_l) % (2 * pi)
                p2_l = (p2_l + step2_l) % (2 * pi)
                p3_l = (p3_l + step3_l) % (2 * pi)
                p4_l = (p4_l + step4_l) % (2 * pi)
                
                p1_r = (p1_r + step1_r) % (2 * pi)
                p2_r = (p2_r + step2_r) % (2 * pi)
                p3_r = (p3_r + step3_r) % (2 * pi)
                p4_r = (p4_r + step4_r) % (2 * pi)
                
                left_sine = (a1_l * sin(p1_l) + a2_l * sin(p2_l) + a3_l * sin(p3_l) + a4_l * sin(p4_l)) if f1_l > 0 else 0.0
                right_sine = (a1_r * sin(p1_r) + a2_r * sin(p2_r) + a3_r * sin(p3_r) + a4_r * sin(p4_r)) if f1_r > 0 else 0.0
                
                # Energize lofi kick thump generator
                kick_val = 0.0
                if sound_key == "energize":
                    # 75 BPM = 0.8s period
                    beat_timer += 1.0 / self.sample_rate
                    if beat_timer >= 0.8:
                        beat_timer = 0.0
                    
                    if beat_timer < 0.20:
                        # 55Hz warm low-pass kick
                        kick_amp = math.exp(-22.0 * beat_timer)
                        kick_val = kick_amp * sin(2 * pi * 55.0 * beat_timer)
                        
                left_n = noise_buffer_left[noise_index]
                right_n = noise_buffer_right[noise_index]
                noise_index = (noise_index + 1) % noise_buffer_size
                
                left_val = synth_beat_mix * left_sine + synth_noise_mix * left_n + 0.10 * kick_val
                right_val = synth_beat_mix * right_sine + synth_noise_mix * right_n + 0.10 * kick_val
                
                left_val *= vol_scale
                right_val *= vol_scale
                
                left_val = max(-1.0, min(1.0, left_val))
                right_val = max(-1.0, min(1.0, right_val))
                
                packed_samples[idx] = int(left_val * 32767)
                packed_samples[idx+1] = int(right_val * 32767)
                idx += 2
                
            phases_l = [p1_l, p2_l, p3_l, p4_l]
            phases_r = [p1_r, p2_r, p3_r, p4_r]
            
            struct_format = f"<{chunk_samples*2}h"
            data = struct_pack(struct_format, *packed_samples)
            
            try:
                self.queue.put(data, timeout=0.1)
            except queue.Full:
                import time
                time.sleep(0.01)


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

class DeepFocusTimer(QMainWindow):
    def __init__(self):
        super().__init__()
        
        # Core State Configuration
        self.settings = tracker.load_settings()
        # Fallback defaults if settings don't have them
        changed = False
        if "pre_focus_seconds" not in self.settings:
            self.settings["pre_focus_seconds"] = 60
            changed = True
        if "bg_sound" not in self.settings:
            self.settings["bg_sound"] = "deep_focus"
            changed = True
        if "bg_volume" not in self.settings:
            self.settings["bg_volume"] = 30
            changed = True
        if changed:
            tracker.save_settings(self.settings)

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
        self.ensure_sounds_generated()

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
        """Sends silent native Windows toast notification via PowerShell WinRT XML API."""
        import subprocess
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
        try:
            # Run PowerShell silently as a subprocess to spawn the notification without native beep sound
            subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_code], capture_output=True, check=True)
        except Exception as e:
            print(f"PowerShell silent toast failed: {e}")
            # Fallback to standard tray icon showMessage if PowerShell fails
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
        tracker.save_settings(self.settings)
        self.update_mute_style(is_muted)
        
        # Dynamically mute/unmute the active background sound
        vol = self.settings.get("bg_volume", 30)
        sound_choice = "off"
        if self.current_state == "focus":
            sound_choice = self.settings.get("bg_sound", "deep_focus")
        elif self.current_state == "pre_focus":
            sound_choice = "calm"
            
        self.set_synth_sound(sound_choice, vol, is_muted)

    def update_mute_style(self, is_muted):
        self.mute_btn.setText("🔇" if is_muted else "🔊")
        self.mute_btn.setToolTip("Unmute chimes" if is_muted else "Mute chimes")

    def toggle_always_on_top(self):
        is_pinned = not self.settings.get("always_on_top", True)
        self.settings["always_on_top"] = is_pinned
        tracker.save_settings(self.settings)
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
                self.tip_content.setText(tip)
                self.play_sound("notification.wav")
                self.show_windows_toast("Ergonomic Check-in", tip)
                
            if self.timer_seconds_left <= 0:
                # Complete the 90-minute session!
                self.play_sound("session_end.wav")
                task_name = self.task_input.text().strip() or "Deep Focus"
                self.show_windows_toast(
                    "Focus Block Complete!", 
                    f"Congratulations! You completed your session: '{task_name}'"
                )
                
                # Save session to history log
                tracker.add_focus_session(self.total_focus_seconds, task_name)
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
        if self.current_state == "ready":
            # Initiate Pre-Focus (60s Prep)
            self.current_state = "pre_focus"
            self.timer_seconds_left = self.settings["pre_focus_seconds"]
            self.tip_cycle_seconds = 0
            self.clock_timer.start(1000)
            
            # Start calming prep sound if background sounds are enabled
            bg_sound_choice = self.settings.get("bg_sound", "deep_focus")
            if bg_sound_choice != "off":
                self.play_bg_sound("calm")
                
            self.update_ui_state()
            
        elif self.current_state in ("pre_focus", "focus"):
            # Pause current timer
            self.previous_state = self.current_state
            self.current_state = "paused"
            self.pause_bg_sound()
            self.update_ui_state()
            
        elif self.current_state == "paused":
            # Resume previous timer
            self.current_state = self.previous_state
            self.resume_bg_sound()
            self.update_ui_state()

    def start_focus_session(self):
        """Transitions into the deep focus countdown block."""
        self.current_state = "focus"
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.timer_seconds_left = self.total_focus_seconds
        self.elapsed_focus_seconds = 0
        
        # Start selected background sound
        self.play_bg_sound(self.settings.get("bg_sound", "deep_focus"))
        
        # Display initial ergonomic advice
        self.tip_content.setText(random.choice(ERGO_TIPS))
        self.update_ui_state()

    def reset_timer(self):
        """Stops timers and restores ready state."""
        self.clock_timer.stop()
        self.stop_bg_sound()
        self.current_state = "ready"
        self.total_focus_seconds = self.settings["focus_duration_minutes"] * 60
        self.timer_seconds_left = self.total_focus_seconds
        self.elapsed_focus_seconds = 0
        self.tip_cycle_seconds = 0
        self.task_input.setText("")
        self.update_ui_state()

    # --- TIP SWITCHER ---
    def update_prep_tip(self):
        # Choose a random or cyclically selected focus prepping tip
        tip = random.choice(PRE_FOCUS_TIPS)
        self.tip_content.setText(tip)

    # --- AUDIO PIPELINE ---
    def ensure_sounds_generated(self):
        sound_files = ["notification.wav", "session_end.wav"]
        needs_generation = any(not os.path.exists(f) for f in sound_files)
        if needs_generation:
            try:
                import generate_sounds
                print("Generating missing sound files...")
                if not os.path.exists("notification.wav"):
                    generate_sounds.generate_wave_file("notification.wav", 2.0, 44100, generate_sounds.make_chime)
                if not os.path.exists("session_end.wav"):
                    generate_sounds.generate_wave_file("session_end.wav", 4.5, 44100, generate_sounds.make_session_end_cascade)
                print("Sound files generated successfully.")
            except Exception as e:
                print(f"Error auto-generating sound files: {e}")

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
            
        # Pull all available chunks from the background generator queue
        while True:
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
                print(f"Error writing to audio output: {e}")

    def play_bg_sound(self, sound_key):
        """Sets the active sound profile on the real-time synthesizer stream and sets the output volume."""
        try:
            vol = self.settings.get("bg_volume", 30)
            muted = self.settings.get("sound_muted", False)
            
            self.set_synth_sound(sound_key, vol, muted)
            self.audio_output.resume()
        except Exception as e:
            print(f"Error playing background sound: {e}")

    def pause_bg_sound(self):
        try:
            self.audio_output.suspend()
        except Exception as e:
            print(f"Error pausing background sound: {e}")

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
            print(f"Error resuming background sound: {e}")

    def stop_bg_sound(self):
        try:
            self.set_synth_sound("off", 0, True)
            self.audio_output.suspend()
        except Exception as e:
            print(f"Error stopping background sound: {e}")

    def play_sound(self, sound_file):
        if self.settings.get("sound_muted", False):
            return
        
        if os.path.exists(sound_file):
            try:
                self.chime_player.setMedia(QMediaContent(QUrl.fromLocalFile(os.path.abspath(sound_file))))
                self.chime_player.setVolume(70)
                self.chime_player.play()
            except Exception as e:
                print(f"Error playing chime via QMediaPlayer: {e}")
                if winsound is not None:
                    try:
                        winsound.PlaySound(sound_file, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    except Exception as ex:
                        print(f"Winsound fallback failed: {ex}")

    # --- TIMING FORMATTING ---
    @staticmethod
    def format_time(seconds):
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def update_stats_display(self):
        total_seconds = tracker.get_today_total_seconds()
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
        tracker.save_settings(self.settings)
        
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

if __name__ == "__main__":
    app = QApplication(sys.argv)
    # Windows taskbar alignment helper to display tray notifications properly
    app.setQuitOnLastWindowClosed(False)
    
    window = DeepFocusTimer()
    window.show()
    sys.exit(app.exec_())
