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
- `notification.wav`: Soft chime for periodic check-ins (1.5s).
- `session_end.wav`: Triumphant arpeggio chime for session completion (3.5s).
