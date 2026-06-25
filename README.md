# Deep Focus Timer

A premium, modern desktop focus utility written in Python with PyQt5. It features a frameless always-on-top layout, custom programmatically-synthesized audio chimes, native Windows toast notifications (completely silent, allowing you to play your custom chime without default Windows notification beeps), and persistent daily statistics tracking.

---

## Features

1. **Elegant Visual Aesthetics**:
   - Frameless glassmorphic widget designed to sit neatly on the side of your monitor.
   - Draggable by clicking and holding anywhere on the window.
   - Glowing indigo/cyan neon ring indicating active progress.
   - Glowing emerald mint ring indicating pre-focus preparation.

2. **Pre-Focus Priming Mode (60s)**:
   - Activates a 60-second prep countdown before a focus session.
   - Cycles through deep-focus prep reminders (e.g., silence phone, close tabs, prepare water).
   - Allows users to pause or skip directly to the focus session.

3. **Anchored Task Focus**:
   - Dedicated field to enter the main task you are working on.
   - Input locks and becomes a glowing target label once deep focus starts to anchor your attention.

4. **Silent Windows Toasts & Posture Reminders**:
   - Integrates with the native Windows Action Center using custom WinRT XML templates.
   - Disables Windows' default beep sound to prevent double-audio cues when playing custom chimes.
   - Every 10 minutes, triggers a sound and displays a physical health check-in (e.g. roll shoulders, squeeze glutes, rest eyes).

5. **Timing Adjustment Panels**:
   - Press the settings button (⚙) to open the configuration slide-out.
   - Customize Focus Duration, Notification Interval, and Pre-Focus prep times. Adjustments save instantly to `settings.json`.

6. **Daily Progress Log**:
   - Logs completed sessions with date, time, duration, and the task name in `focus_history.json`.
   - Computes total accumulated focus time for today, updating the dashboard in real-time.

7. **Background Binaural Beats & Sound Masking**:
   - Generates dynamic, custom-engineered stereo waveforms in real-time (online generation).
   - Programmed with dynamic prep-to-work sound transitions (relaxing alpha prep wave to deep-focus gamma beat) using phase-accumulation for clicks-free transitions.
   - Adjustable background sound profiles and relative volumes save instantly to your configuration.

---

## The Science of Binaural Beats & Sound Therapy

Our background sound generator uses two key acoustic concepts to align and shield your cognitive state:

1. **Binaural Beats (Neural Entrainment)**: When wearing headphones, presenting slightly different frequencies to each ear causes the brain's auditory center to perceive a third rhythmic beat equal to the mathematical difference. This encourages your brain waves to match the frequency:
   - **Calming Prep (8 Hz Alpha)**: Eases anxiety, drops visual processing stress, and primes the brain for focused attention.
   - **Energize (15 Hz Beta)**: Promotes active analytical thinking, verbal communication, and cognitive energy.
   - **Deep Focus (40 Hz Gamma)**: Associated with peak information processing, visual-spatial binding, and high executive concentration.

2. **Leaked-Integrator Brown Noise (Acoustic Shielding)**: Unlike white noise, brown noise has a 1/f² power spectrum density, resulting in a deeper, warmer sound like a soft waterfall. This serves as a powerful auditory mask, smoothing out abrupt ambient noises (doors slamming, cars passing) to prevent distractions from interrupting your deep work state.

### Mathematical Parameters & Generation Constraints

To generate comfortable, effective, and clicks-free loops, the generator enforces specific digital signal processing (DSP) rules:

* **Low-Frequency Carrier Wave Constraint**: Binaural beats are only integrated by the human brain when carrier frequencies are low (typically below 1000 Hz, with a hard upper bound at 1500 Hz). The app utilizes warm, comfortable carrier frequencies ($f_c$) between 120 Hz and 180 Hz to prevent ear fatigue.
* **Frequency Alignment Logic**: 
  - Left Channel Frequency: $f_{\text{left}} = f_c$
  - Right Channel Frequency: $f_{\text{right}} = f_c + \Delta f$ (where $\Delta f$ is the target brainwave beat: 8 Hz, 15 Hz, or 40 Hz).
  - Since the audio loops are exactly 10.0 seconds long, any integer frequency completes a whole number of cycles, ensuring a seamless start-to-end phase transition and preventing clicks.
* **Leaked Integrator Constant ($\lambda = 0.99$)**: Brown noise is simulated by integrating white noise. To prevent numerical divergence (DC drift), we use a leaked integrator formula:
  $$y_t = 0.99 \cdot y_{t-1} + 0.05 \cdot x_t$$
  This creates a smooth -6 dB/octave attenuation curve.
* **Equal-Power Crossfade**: Traditional linear crossfades cause a -3 dB volume dip at the loop boundary. We implement a trigonometric crossfade over the last 1.0s ($44,100$ samples) using:
  $$\text{Gain}_{\text{fade-out}} = \cos\left((1 - \alpha)\frac{\pi}{2}\right), \quad \text{Gain}_{\text{fade-in}} = \sin\left(\alpha\frac{\pi}{2}\right)$$
  This guarantees that total signal power ($\text{Gain}_{\text{fade-out}}^2 + \text{Gain}_{\text{fade-in}}^2 = 1.0$) remains perfectly constant across loops.
* **Acoustic Mix Ratio**: Fused at 30% binaural beat sine waves and 70% brown noise, placing the binaural beat as a subtle underlying carrier while masking ambient sound.

### Credible Research References

* **Gamma Beats & Cognitive Flexibility (40 Hz)**: 
  * Lorenza S. Colzato et al. (2016) demonstrated that 40 Hz Gamma binaural beats significantly bias cognitive-control styles towards flexibility rather than persistence, improving performance in dual-task settings.
  * Read the paper: [Frontiers in Psychiatry - High-Frequency Binaural Beats Increase Cognitive Flexibility](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4877508/).
* **Beta Beats & Vigilance (15-24 Hz)**:
  * James D. Lane et al. (1998) showed that Beta-frequency binaural beats (16 Hz and 24 Hz) significantly improve vigilance, target detection rate, and mood during sustained tasks compared to Theta/Delta beats or control tones.
  * Read the paper: [Physiology & Behavior - Binaural auditory beats affect vigilance performance and mood](https://pubmed.ncbi.nlm.nih.gov/9852210/).
* **Noise Masking & Stochastic Resonance**:
  * Göran B. W. Söderlund et al. (2007) explored the phenomenon of auditory stochastic resonance, showing how continuous background noise enhances cognitive and memory thresholds, particularly helping to focus inattentive minds.
  * Read the paper: [Journal of Child Psychology and Psychiatry - The effects of background white noise on memory performance](https://pubmed.ncbi.nlm.nih.gov/17651213/).

---

## Installation & Setup

1. **Activate your environment**:
   Make sure you are in your conda environment:
   ```powershell
   conda activate hwi
   ```

2. **Install Dependencies**:
   Install PyQt5 if it isn't already installed:
   ```powershell
   pip install -r requirements.txt
   ```

3. **Generate Custom Audio files**:
   Synthesize the notification and session-end WAV chimes locally:
   ```powershell
   python generate_sounds.py
   ```

4. **Launch the Timer**:
   Start the application:
   ```powershell
   python focus_timer.py
   ```

---

## File Architecture

- `focus_timer.py`: Main controller handling layouts, dragging logic, the state machine, timers, and notifications.
- `circular_progress.py`: Custom paint canvas widget drawing the glowing rings and text readouts.
- `tracker.py`: Utility functions reading/writing focus logs (`focus_history.json`) and settings (`settings.json`).
- `generate_sounds.py`: Mathematically synthesizes dual-tone decay chimes.
- `notification.wav`: Soft chime for periodic check-ins (2.0s).
- `session_end.wav`: Triumphant arpeggio chime for session completion (4.5s).
