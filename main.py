import sys
import logging
import os
from PyQt5.QtWidgets import QApplication
from ui import DeepFocusTimer

# Ensure runtime directories exist
os.makedirs("data", exist_ok=True)
os.makedirs(os.path.join("resources", "sounds"), exist_ok=True)

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] (%(threadName)s) %(message)s',
    handlers=[
        logging.FileHandler(os.path.join("data", "focus_timer.log"), encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def main():
    logger.info("Application starting...")
    app = QApplication(sys.argv)
    
    # Windows taskbar alignment helper to display tray notifications properly
    app.setQuitOnLastWindowClosed(False)
    
    window = DeepFocusTimer()
    window.show()
    logger.info("Application main window visible. Starting Qt event loop.")
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
