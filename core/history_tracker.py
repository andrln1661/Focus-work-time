"""Module for tracking focus history by saving sessions to and loading them from JSON files."""

import json
import os
import logging
from datetime import datetime
from typing import TypedDict, List

logger = logging.getLogger(__name__)


class SessionDict(TypedDict):
    """Schema definition for a single completed focus session."""

    timestamp: str
    date: str
    duration_seconds: int
    task: str


class HistoryDict(TypedDict):
    """Schema definition for the entire history JSON document."""

    sessions: List[SessionDict]


class HistoryTracker:
    """Tracks, loads, and accumulates daily focus sessions on disk."""

    def __init__(self, filepath: str = "data/focus_history.json") -> None:
        """Initialize the HistoryTracker.

        Args:
            filepath (str): The file path to the focus history JSON file.
        """
        self.filepath: str = filepath

        # Ensure directory structure is built on instantiation
        os.makedirs(os.path.dirname(os.path.abspath(self.filepath)), exist_ok=True)

    def load_history(self) -> HistoryDict:
        """Load focus history from the JSON file, creating it if missing.

        Returns:
            HistoryDict: The completed sessions history.
        """
        if not os.path.exists(self.filepath):
            initial_data: HistoryDict = {"sessions": []}
            self.save_history(initial_data)
            return initial_data
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                data: HistoryDict = json.load(f)
                if "sessions" not in data:
                    data["sessions"] = []
                return data
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error loading history: {e}", exc_info=True)
            return {"sessions": []}
        except OSError as e:
            logger.error(f"OS error loading history: {e}", exc_info=True)
            return {"sessions": []}

    def save_history(self, history_data: HistoryDict) -> None:
        """Save history data to the JSON file on disk.

        Args:
            history_data (HistoryDict): The history data payload to save.
        """
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(history_data, f, indent=4)
        except OSError as e:
            logger.error(f"OS error saving history: {e}", exc_info=True)

    def add_focus_session(self, duration_seconds: int, task_name: str) -> None:
        """Append a new completed focus session to the history log.

        Args:
            duration_seconds (int): Length of the completed focus session in seconds.
            task_name (str): Name of the target focus task.
        """
        if duration_seconds <= 0:
            return

        history: HistoryDict = self.load_history()
        now: datetime = datetime.now()
        session: SessionDict = {
            "timestamp": now.isoformat(),
            "date": now.strftime("%Y-%m-%d"),
            "duration_seconds": duration_seconds,
            "task": task_name.strip() if task_name else "Deep Focus Session",
        }
        history["sessions"].append(session)
        self.save_history(history)

    def get_today_total_seconds(self) -> int:
        """Calculate the total focus seconds accumulated today.

        Returns:
            int: Cumulative focus time in seconds today.
        """
        history: HistoryDict = self.load_history()
        today_str: str = datetime.now().strftime("%Y-%m-%d")
        total_seconds: int = 0
        for session in history.get("sessions", []):
            if session.get("date") == today_str:
                total_seconds += session.get("duration_seconds", 0)
        return total_seconds
