"""Module for procedurally generating chime and session completion WAV audio assets."""

import wave
import struct
import math
import os
import logging
from typing import Callable

logger = logging.getLogger(__name__)


def generate_wave_file(
    filename: str,
    duration: float,
    sample_rate: int,
    wave_function: Callable[[float], float],
) -> None:
    """Generate a 16-bit mono WAV file using a custom mathematical oscillator function.

    Args:
        filename (str): Target path to write the output WAV file.
        duration (float): Length of the generated audio in seconds.
        sample_rate (int): Sampling rate of the audio (e.g., 44100).
        wave_function (Callable[[float], float]): Math function mapping time (float) to amplitude (-1.0 to 1.0).
    """
    num_samples: int = int(duration * sample_rate)

    os.makedirs(os.path.dirname(os.path.abspath(filename)), exist_ok=True)

    try:
        with wave.open(filename, "w") as wav_file:
            # Channels: 1 (mono), Sample Width: 2 bytes (16-bit), Frame Rate: sample_rate
            wav_file.setparams(
                (1, 2, sample_rate, num_samples, "NONE", "not compressed")
            )

            for i in range(num_samples):
                t: float = i / sample_rate
                value: float = wave_function(t)

                # Clip value to standard 16-bit range
                value = max(-1.0, min(1.0, value))

                # Convert float value (-1.0 to 1.0) to 16-bit signed integer
                packed_value: bytes = struct.pack("<h", int(value * 32767))
                wav_file.writeframes(packed_value)
        logger.info(f"Successfully generated wav file: '{filename}'")
    except wave.Error as e:
        logger.error(f"Wave package error generating wav file '{filename}': {e}", exc_info=True)
    except OSError as e:
        logger.error(f"OS error generating wav file '{filename}': {e}", exc_info=True)


def make_chime(t: float) -> float:
    """Generate a non-disruptive periodic chime using a warm D major triad.

    Uses a soft sinusoidal swell (0.4s fade-in) and slow decay to prevent startle responses.
    Duration: 2.0 seconds.

    Args:
        t (float): Current time sample in seconds.

    Returns:
        float: Output signal amplitude at time t.
    """
    if t > 2.0:
        return 0.0

    # Warm, harmonic mid-range frequencies: D4 (293.66 Hz), F#4 (369.99 Hz), A4 (440.00 Hz)
    freqs: list[float] = [293.66, 369.99, 440.00]
    signal: float = sum(0.33 * math.sin(2 * math.pi * f * t) for f in freqs)

    # Envelope shaping
    if t < 0.4:
        # Soft rise time (Swell)
        envelope: float = math.sin((math.pi / 2) * (t / 0.4))
    else:
        # Smooth natural decay
        decay_t: float = t - 0.4
        envelope = math.exp(-2.5 * decay_t)

    return signal * envelope


def make_session_end_cascade(t: float) -> float:
    """Generate a peaceful ambient synthesised swell (C3, G3, C4, E4, G4 major chord).

    Features an extremely slow fade-in (1.0s) and long resonant decay (3.5s).
    Duration: 4.5 seconds.

    Args:
        t (float): Current time sample in seconds.

    Returns:
        float: Output signal amplitude at time t.
    """
    if t > 4.5:
        return 0.0

    # Rich, grounded chord elements
    freqs: list[float] = [130.81, 196.00, 261.63, 329.63, 392.00]
    signal: float = sum(0.2 * math.sin(2 * math.pi * f * t) for f in freqs)

    # Envelope shaping
    if t < 1.0:
        # Ambient fade-in
        envelope: float = math.sin((math.pi / 2) * (t / 1.0))
    else:
        # Long tail decay
        decay_t: float = t - 1.0
        envelope = math.exp(-1.5 * decay_t)

    return signal * envelope


def ensure_sounds_generated(sound_dir: str = "resources/sounds") -> None:
    """Verify that chime sound assets exist, generating them if they are missing.

    Args:
        sound_dir (str): Relative or absolute path to the directory for sound assets.
    """
    notification_path: str = os.path.join(sound_dir, "notification.wav")
    session_end_path: str = os.path.join(sound_dir, "session_end.wav")

    needs_generation: bool = not os.path.exists(
        notification_path
    ) or not os.path.exists(session_end_path)
    if needs_generation:
        logger.info("One or more sound files are missing. Starting generation...")
        sample_rate: int = 44100
        if not os.path.exists(notification_path):
            generate_wave_file(notification_path, 2.0, sample_rate, make_chime)
        if not os.path.exists(session_end_path):
            generate_wave_file(
                session_end_path, 4.5, sample_rate, make_session_end_cascade
            )
        logger.info("Sound files generation complete.")
    else:
        logger.info("All chime sound assets are present.")
