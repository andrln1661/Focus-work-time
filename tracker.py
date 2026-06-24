import json
import os
from datetime import datetime

SETTINGS_FILE = "settings.json"
HISTORY_FILE = "focus_history.json"

DEFAULT_SETTINGS = {
    "focus_duration_minutes": 90,
    "notification_interval_minutes": 10,
    "always_on_top": True,
    "sound_muted": False
}

def load_settings():
    """Loads settings from settings.json, creating it if it doesn't exist."""
    if not os.path.exists(SETTINGS_FILE):
        save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS.copy()
    try:
        with open(SETTINGS_FILE, "r") as f:
            settings = json.load(f)
            # Ensure all default keys exist
            for key, val in DEFAULT_SETTINGS.items():
                if key not in settings:
                    settings[key] = val
            return settings
    except Exception as e:
        print(f"Error loading settings: {e}")
        return DEFAULT_SETTINGS.copy()

def save_settings(settings):
    """Saves settings to settings.json."""
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings, f, indent=4)
    except Exception as e:
        print(f"Error saving settings: {e}")

def load_history():
    """Loads focus history from focus_history.json, creating it if it doesn't exist."""
    if not os.path.exists(HISTORY_FILE):
        initial_data = {"sessions": []}
        save_history(initial_data)
        return initial_data
    try:
        with open(HISTORY_FILE, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading history: {e}")
        return {"sessions": []}

def save_history(history_data):
    """Saves history data to focus_history.json."""
    try:
        with open(HISTORY_FILE, "w") as f:
            json.dump(history_data, f, indent=4)
    except Exception as e:
        print(f"Error saving history: {e}")

def add_focus_session(duration_seconds, task_name):
    """Appends a new focus session to the history log."""
    if duration_seconds <= 0:
        return
    
    history = load_history()
    now = datetime.now()
    session = {
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "duration_seconds": duration_seconds,
        "task": task_name.strip() if task_name else "Deep Focus Session"
    }
    history["sessions"].append(session)
    save_history(history)

def get_today_total_seconds():
    """Calculates the total focus seconds accumulated today."""
    history = load_history()
    today_str = datetime.now().strftime("%Y-%m-%d")
    total_seconds = 0
    for session in history.get("sessions", []):
        if session.get("date") == today_str:
            total_seconds += session.get("duration_seconds", 0)
    return total_seconds
