"""Module for procedural stereo audio generation, running in a dedicated background thread."""

import threading
import queue
import math
import random
import logging
from enum import Enum

logger = logging.getLogger(__name__)


class SoundChoice(Enum):
    """Categorical values for the supported background noise profiles."""

    OFF = "off"
    DEEP_FOCUS = "deep_focus"
    ENERGIZE = "energize"
    CALM = "calm"
    BROWN_NOISE = "brown_noise"


class AudioGeneratorThread(threading.Thread):
    """Background thread that synthesizes binaural beats and brown noise.

    Decoupled from the GUI thread to ensure smooth and glitch-free audio playback.
    Procedurally generates musical ambient chord pads with glides and LFO modulations.
    """

    def __init__(self, sample_rate: int = 44100) -> None:
        """Initialize the background audio generator thread.

        Args:
            sample_rate (int): Audio sampling rate (default 44100 Hz).
        """
        super().__init__()
        self.sample_rate: int = sample_rate
        self.daemon: bool = True
        self.running: bool = True
        self.name: str = "AudioGenThread"

        # Thread-safe queue for buffered audio chunks
        # 5 chunks of 40ms = 200ms of buffer
        self.queue: queue.Queue[bytes] = queue.Queue(maxsize=5)

        # Shared Audio States
        self.sound_key: str = SoundChoice.OFF.value
        self.volume: int = 30
        self.muted: bool = False
        self.state_lock: threading.Lock = threading.Lock()

    def update_settings(self, sound_key: str, volume: int, muted: bool) -> None:
        """Update active audio settings thread-safely and purge audio queue on transition.

        Args:
            sound_key (str): Sound key matching SoundChoice values.
            volume (int): Playback volume level (0 to 100).
            muted (bool): Flag indicating if the background audio is muted.
        """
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

    def run(self) -> None:
        """Execute the procedural audio synthesis loop.

        Generates ambient chord progressions, applies LFO modulations, and streams
        PCM stereo data chunks to the output queue.
        """
        import array
        import time

        logger.info("Audio generator thread starting.")

        # Pre-generate spacious stereo brown noise buffers (10 seconds each)
        noise_buffer_size: int = 441000
        noise_buffer_left: list[float] = []
        noise_buffer_right: list[float] = []

        curr_l: float = 0.0
        curr_r: float = 0.0
        random_f = random.random
        for _ in range(noise_buffer_size):
            rl: float = random_f() * 2.0 - 1.0
            rr: float = random_f() * 2.0 - 1.0
            # Higher leak coefficient (0.997) and lower scale (0.003) for extremely smooth brown noise (no high frequency crackle!)
            curr_l = 0.997 * curr_l + 0.003 * rl
            curr_r = 0.997 * curr_r + 0.003 * rr
            noise_buffer_left.append(curr_l * 12.0)
            noise_buffer_right.append(curr_r * 12.0)

        # Smooth the loop boundary of the noise buffers to prevent any loop clicks (fade length: 1.0s = 44100 samples)
        fade_len: int = 44100
        for i in range(fade_len):
            alpha: float = i / fade_len
            idx_from_end: int = noise_buffer_size - fade_len + i
            noise_buffer_left[idx_from_end] = (1.0 - alpha) * noise_buffer_left[
                idx_from_end
            ] + alpha * noise_buffer_left[i]
            noise_buffer_right[idx_from_end] = (1.0 - alpha) * noise_buffer_right[
                idx_from_end
            ] + alpha * noise_buffer_right[i]

        noise_index: int = 0

        # 4 oscillator voices phases
        phases_l: list[float] = [0.0, 0.0, 0.0, 0.0]
        phases_r: list[float] = [0.0, 0.0, 0.0, 0.0]

        # Current active frequencies (for smooth gliding)
        current_freqs_l: list[float] = [0.0, 0.0, 0.0, 0.0]
        current_freqs_r: list[float] = [0.0, 0.0, 0.0, 0.0]

        # Target frequencies
        target_freqs_l: list[float] = [0.0, 0.0, 0.0, 0.0]
        target_freqs_r: list[float] = [0.0, 0.0, 0.0, 0.0]

        # 40ms chunk size
        chunk_samples: int = int(self.sample_rate * 0.04)

        # Pre-allocate array.array('h') for signed 16-bit integers to reuse buffer
        packed_samples: array.array[int] = array.array("h", [0] * (chunk_samples * 2))

        # Musical chord progressions (roots and harmonies)
        progressions: dict[str, tuple[float, float, float, float]] = {
            "deep_focus": [
                (65.41, 98.00, 155.56, 233.08),  # Cm9 pad (C2, G2, Eb3, Bb3)
                (55.00, 77.78, 130.81, 196.00),  # Abmaj7 pad (Ab1, Eb2, C3, G3)
                (87.31, 130.81, 207.65, 311.13),  # Fm9 pad (F2, C3, Ab3, Eb4)
            ],
            "energize": [
                (87.31, 110.00, 130.81, 164.81),  # Fmaj7 bright pad (F2, A2, C3, E3)
                (98.00, 123.47, 146.83, 185.00),  # Gmaj7 bright pad (G2, B2, D3, F#3)
                (110.00, 138.61, 164.81, 207.65),  # Amaj7 bright pad (A2, C#3, E3, G#3)
                (82.41, 103.83, 123.47, 164.81),  # E7 active pad (E2, G#2, B2, E3)
            ],
            "calm": [
                (65.41, 130.81, 164.81, 246.94),  # Cmaj7 meditative (C2, C3, E3, B3)
                (87.31, 174.61, 220.00, 329.63),  # Fmaj7 meditative (F2, F3, A3, E4)
                (98.00, 196.00, 246.94, 369.99),  # Gmaj7 meditative (G2, G3, B3, F#4)
            ],
        }

        # Binaural offsets (beat frequencies)
        beat_offsets: dict[str, float] = {
            "deep_focus": 40.0,
            "energize": 15.0,
            "calm": 8.0,
            "brown_noise": 0.0,
            "off": 0.0,
        }

        chord_timer: float = 0.0
        chord_index: int = 0
        beat_timer: float = 0.0

        sin = math.sin
        pi = math.pi

        # LFO phase for modulation
        lfo_phase: float = 0.0
        tremolo_phase: float = 0.0
        filter_phase: float = 0.0

        while self.running:
            with self.state_lock:
                sound_key = self.sound_key
                volume = self.volume
                muted = self.muted

            if sound_key == SoundChoice.OFF.value or muted or volume <= 0:
                # Reset frequencies when stopped to start instantly on next run without slides
                current_freqs_l = [0.0, 0.0, 0.0, 0.0]
                current_freqs_r = [0.0, 0.0, 0.0, 0.0]
                target_freqs_l = [0.0, 0.0, 0.0, 0.0]
                target_freqs_r = [0.0, 0.0, 0.0, 0.0]
                chord_timer = 0.0
                chord_index = 0
                beat_timer = 0.0

                # Clear queue to free memory/latency backlog when sound is disabled
                try:
                    while not self.queue.empty():
                        self.queue.get_nowait()
                except queue.Empty:
                    pass

                time.sleep(0.1)
                continue

            # If we have a chord progression, get active chord target freqs
            if sound_key in progressions:
                prog = progressions[sound_key]
                offset: float = beat_offsets.get(sound_key, 0.0)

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
                        current_freqs_l[i] += 0.03 * (
                            target_freqs_l[i] - current_freqs_l[i]
                        )
                        current_freqs_r[i] += 0.03 * (
                            target_freqs_r[i] - current_freqs_r[i]
                        )
                else:
                    current_freqs_l[i] = 0.0
                    current_freqs_r[i] = 0.0

            vol_scale: float = volume / 100.0

            # Setup mix values and LFO modulation styles per sound key
            if sound_key == "deep_focus":
                synth_beat_mix: float = 0.40
                synth_noise_mix: float = 0.60

                # Slow deep space breathing LFO (0.05 Hz)
                lfo_phase += 2 * pi * 0.05 / self.sample_rate
                swell: float = 0.85 + 0.15 * sin(lfo_phase)

                # Sweep the amplitudes of the voices to create texture (filter sweep style)
                filter_phase += 2 * pi * 0.02 / self.sample_rate
                sweep: float = 0.5 + 0.5 * sin(filter_phase)
                mod_left_amp: list[float] = [
                    swell * 0.40,
                    swell * 0.25 * sweep,
                    swell * 0.20 * (1.0 - sweep),
                    swell * 0.15 * sweep,
                ]
                mod_right_amp = mod_left_amp

            elif sound_key == "energize":
                synth_beat_mix = 0.45
                synth_noise_mix = 0.45  # Leave 10% headroom for lofi drum beats!

                # Rhythmic Rhodes tremolo/vibrato (4.5 Hz)
                tremolo_phase += 2 * pi * 4.5 / self.sample_rate
                tremolo: float = 0.82 + 0.18 * sin(tremolo_phase)
                mod_left_amp = [
                    tremolo * 0.35,
                    tremolo * 0.25,
                    tremolo * 0.22,
                    tremolo * 0.18,
                ]
                mod_right_amp = mod_left_amp

            elif sound_key == "calm":
                synth_beat_mix = 0.35
                synth_noise_mix = 0.65
                # Slow meditative LFO (0.08 Hz)
                lfo_phase += 2 * pi * 0.08 / self.sample_rate
                swell = 0.75 + 0.25 * sin(lfo_phase)
                mod_left_amp = [swell * 0.40, swell * 0.25, swell * 0.20, swell * 0.15]
                mod_right_amp = mod_left_amp

            else:  # brown_noise
                synth_beat_mix = 0.0
                synth_noise_mix = 1.0
                mod_left_amp = [0.0, 0.0, 0.0, 0.0]
                mod_right_amp = [0.0, 0.0, 0.0, 0.0]

            idx: int = 0

            # Local copies of loop variables for speed optimization
            f1_l, f2_l, f3_l, f4_l = current_freqs_l
            f1_r, f2_r, f3_r, f4_r = current_freqs_r

            step1_l: float = 2 * pi * f1_l / self.sample_rate
            step2_l: float = 2 * pi * f2_l / self.sample_rate
            step3_l: float = 2 * pi * f3_l / self.sample_rate
            step4_l: float = 2 * pi * f4_l / self.sample_rate

            step1_r: float = 2 * pi * f1_r / self.sample_rate
            step2_r: float = 2 * pi * f2_r / self.sample_rate
            step3_r: float = 2 * pi * f3_r / self.sample_rate
            step4_r: float = 2 * pi * f4_r / self.sample_rate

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

                left_sine: float = (
                    (
                        a1_l * sin(p1_l)
                        + a2_l * sin(p2_l)
                        + a3_l * sin(p3_l)
                        + a4_l * sin(p4_l)
                    )
                    if f1_l > 0
                    else 0.0
                )
                right_sine: float = (
                    (
                        a1_r * sin(p1_r)
                        + a2_r * sin(p2_r)
                        + a3_r * sin(p3_r)
                        + a4_r * sin(p4_r)
                    )
                    if f1_r > 0
                    else 0.0
                )

                # Energize lofi kick thump generator
                kick_val: float = 0.0
                if sound_key == "energize":
                    # 75 BPM = 0.8s period
                    beat_timer += 1.0 / self.sample_rate
                    if beat_timer >= 0.8:
                        beat_timer = 0.0

                    if beat_timer < 0.20:
                        # 55Hz warm low-pass kick
                        kick_amp: float = math.exp(-22.0 * beat_timer)
                        kick_val = kick_amp * sin(2 * pi * 55.0 * beat_timer)

                left_n: float = noise_buffer_left[noise_index]
                right_n: float = noise_buffer_right[noise_index]
                noise_index = (noise_index + 1) % noise_buffer_size

                left_val: float = (
                    synth_beat_mix * left_sine + synth_noise_mix * left_n + 0.10 * kick_val
                )
                right_val: float = (
                    synth_beat_mix * right_sine + synth_noise_mix * right_n + 0.10 * kick_val
                )

                left_val *= vol_scale
                right_val *= vol_scale

                left_val = max(-1.0, min(1.0, left_val))
                right_val = max(-1.0, min(1.0, right_val))

                # Write directly to array in-place to save memory allocation
                packed_samples[idx] = int(left_val * 32767)
                packed_samples[idx + 1] = int(right_val * 32767)
                idx += 2

            phases_l = [p1_l, p2_l, p3_l, p4_l]
            phases_r = [p1_r, p2_r, p3_r, p4_r]

            data: bytes = packed_samples.tobytes()

            try:
                self.queue.put(data, timeout=0.1)
            except queue.Full:
                time.sleep(0.01)

        logger.info("Audio generator thread exiting.")
