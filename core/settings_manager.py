import json
import os
import logging

logger = logging.getLogger(__name__)

class SettingsManager:
    DEFAULT_SETTINGS = {
        "focus_duration_minutes": 90,
        "notification_interval_minutes": 10,
        "always_on_top": True,
        "sound_muted": False,
        "pre_focus_seconds": 60,
        "bg_sound": "deep_focus",
        "bg_volume": 30
    }

    def __init__(self, filepath="data/settings.json"):
        self.filepath = filepath

    def load_settings(self):
        """Loads settings from JSON file, creating it if it doesn't exist."""
        # Ensure parent directory exists
        os.makedirs(os.path.dirname(os.path.abspath(self.filepath)), exist_ok=True)
        if not os.path.exists(self.filepath):
            self.save_settings(self.DEFAULT_SETTINGS)
            return self.DEFAULT_SETTINGS.copy()
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                settings = json.load(f)
                # Ensure all default keys exist
                for key, val in self.DEFAULT_SETTINGS.items():
                    if key not in settings:
                        settings[key] = val
                return settings
        except Exception as e:
            logger.error(f"Error loading settings: {e}", exc_info=True)
            return self.DEFAULT_SETTINGS.copy()

    def save_settings(self, settings):
        """Saves settings to JSON file."""
        # Ensure parent directory exists
        os.makedirs(os.path.dirname(os.path.abspath(self.filepath)), exist_ok=True)
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(settings, f, indent=4)
        except Exception as e:
            logger.error(f"Error saving settings: {e}", exc_info=True)
