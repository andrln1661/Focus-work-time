"""Module for managing application settings, saving and loading them from JSON files."""

import json
import os
import logging
from typing import TypedDict

logger = logging.getLogger(__name__)


class SettingsDict(TypedDict):
    """Schema definition for the application settings dictionary."""

    focus_duration_minutes: int
    notification_interval_minutes: int
    always_on_top: bool
    sound_muted: bool
    pre_focus_seconds: int
    bg_sound: str
    bg_volume: int


class SettingsManager:
    """Manages application configurations by storing and retrieving settings on disk."""

    DEFAULT_SETTINGS: SettingsDict = {
        "focus_duration_minutes": 90,
        "notification_interval_minutes": 10,
        "always_on_top": True,
        "sound_muted": False,
        "pre_focus_seconds": 60,
        "bg_sound": "deep_focus",
        "bg_volume": 30,
    }

    def __init__(self, filepath: str = "data/settings.json") -> None:
        """Initialize SettingsManager with the destination settings filepath.

        Args:
            filepath (str): The system path to the settings JSON file.
        """
        self.filepath: str = filepath

    def load_settings(self) -> SettingsDict:
        """Load settings from the JSON file, creating it with defaults if missing.

        Returns:
            SettingsDict: The loaded settings configuration.
        """
        os.makedirs(os.path.dirname(os.path.abspath(self.filepath)), exist_ok=True)
        if not os.path.exists(self.filepath):
            self.save_settings(self.DEFAULT_SETTINGS)
            return self.DEFAULT_SETTINGS.copy()
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                settings: SettingsDict = json.load(f)
                # Ensure all default keys exist
                for key, val in self.DEFAULT_SETTINGS.items():
                    if key not in settings:
                        settings[key] = val  # type: ignore[literal-required]
                return settings
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error loading settings: {e}", exc_info=True)
            return self.DEFAULT_SETTINGS.copy()
        except OSError as e:
            logger.error(f"OS error loading settings: {e}", exc_info=True)
            return self.DEFAULT_SETTINGS.copy()

    def save_settings(self, settings: SettingsDict) -> None:
        """Save settings configuration to the JSON file on disk.

        Args:
            settings (SettingsDict): The settings payload to write.
        """
        os.makedirs(os.path.dirname(os.path.abspath(self.filepath)), exist_ok=True)
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(settings, f, indent=4)
        except OSError as e:
            logger.error(f"OS error saving settings: {e}", exc_info=True)
