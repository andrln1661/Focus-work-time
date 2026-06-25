import wave
import struct
import math
import os

def generate_wave_file(filename, duration, sample_rate, wave_function):
    """
    Generates a 16-bit mono WAV file using a custom mathematical function.
    """
    num_samples = int(duration * sample_rate)
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(os.path.abspath(filename)), exist_ok=True)
    
    with wave.open(filename, 'w') as wav_file:
        # Channels: 1 (mono), Sample Width: 2 bytes (16-bit), Frame Rate: sample_rate
        wav_file.setparams((1, 2, sample_rate, num_samples, 'NONE', 'not compressed'))
        
        for i in range(num_samples):
            t = i / sample_rate
            value = wave_function(t)
            
            # Clip value to standard 16-bit range
            value = max(-1.0, min(1.0, value))
            
            # Convert float value (-1.0 to 1.0) to 16-bit signed integer
            packed_value = struct.pack('<h', int(value * 32767))
            wav_file.writeframes(packed_value)

def make_chime(t):
    """
    A non-disruptive periodic chime using a warm D major triad.
    Uses a soft sinusoidal swell (0.4s fade-in) and slow decay to prevent startle responses.
    Duration: 2.0 seconds.
    """
    if t > 2.0:
        return 0.0
    
    # Warm, harmonic mid-range frequencies: D4 (293.66 Hz), F#4 (369.99 Hz), A4 (440.00 Hz)
    freqs = [293.66, 369.99, 440.00]
    signal = sum(0.33 * math.sin(2 * math.pi * f * t) for f in freqs)
    
    # Envelope shaping
    if t < 0.4:
        # Soft rise time (Swell)
        envelope = math.sin((math.pi / 2) * (t / 0.4))
    else:
        # Smooth natural decay
        decay_t = t - 0.4
        envelope = math.exp(-2.5 * decay_t)
        
    return signal * envelope

def make_session_end_cascade(t):
    """
    A peaceful ambient synthesised swell (C3, G3, C4, E4, G4 major chord).
    Features an extremely slow fade-in (1.0s) and long resonant decay (3.5s).
    Duration: 4.5 seconds.
    """
    if t > 4.5:
        return 0.0
    
    # Rich, grounded chord elements
    freqs = [130.81, 196.00, 261.63, 329.63, 392.00]
    signal = sum(0.2 * math.sin(2 * math.pi * f * t) for f in freqs)
    
    # Envelope shaping
    if t < 1.0:
        # Ambient fade-in
        envelope = math.sin((math.pi / 2) * (t / 1.0))
    else:
        # Long tail decay
        decay_t = t - 1.0
        envelope = math.exp(-1.5 * decay_t)
        
    return signal * envelope

def main():
    sample_rate = 44100
    
    print("Generating notification chime...")
    generate_wave_file("notification.wav", 2.0, sample_rate, make_chime)
    print("notification.wav created.")
    
    print("Generating session end cascade...")
    generate_wave_file("session_end.wav", 4.5, sample_rate, make_session_end_cascade)
    print("session_end.wav created.")

if __name__ == "__main__":
    main()

