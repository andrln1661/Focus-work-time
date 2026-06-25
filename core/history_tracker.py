import json
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class HistoryTracker:
    def __init__(self, filepath="data/focus_history.json"):
        self.filepath = filepath

    def load_history(self):
        """Loads focus history from JSON file, creating it if it doesn't exist."""
        # Ensure parent directory exists
        os.makedirs(os.path.dirname(os.path.abspath(self.filepath)), exist_ok=True)
        if not os.path.exists(self.filepath):
            initial_data = {"sessions": []}
            self.save_history(initial_data)
            return initial_data
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading history: {e}", exc_info=True)
            return {"sessions": []}

    def save_history(self, history_data):
        """Saves history data to JSON file."""
        # Ensure parent directory exists
        os.makedirs(os.path.dirname(os.path.abspath(self.filepath)), exist_ok=True)
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(history_data, f, indent=4)
        except Exception as e:
            logger.error(f"Error saving history: {e}", exc_info=True)

    def add_focus_session(self, duration_seconds, task_name):
        """Appends a new focus session to the history log."""
        if duration_seconds <= 0:
            return
        
        history = self.load_history()
        now = datetime.now()
        session = {
            "timestamp": now.isoformat(),
            "date": now.strftime("%Y-%m-%d"),
            "duration_seconds": duration_seconds,
            "task": task_name.strip() if task_name else "Deep Focus Session"
        }
        history["sessions"].append(session)
        self.save_history(history)

    def get_today_total_seconds(self):
        """Calculates the total focus seconds accumulated today."""
        history = self.load_history()
        today_str = datetime.now().strftime("%Y-%m-%d")
        total_seconds = 0
        for session in history.get("sessions", []):
            if session.get("date") == today_str:
                total_seconds += session.get("duration_seconds", 0)
        return total_seconds
