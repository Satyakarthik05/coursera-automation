import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BASE_DIR / "data"
MERGED_VIDEOS_DIR = DATA_DIR / "merged_videos"
STATE_FILE = DATA_DIR / "course_state.json"
BROWSER_PROFILE_DIR = BASE_DIR / "browser_profile"

PORT = int(os.environ.get("PORT", "8766"))
HOST = os.environ.get("HOST", "127.0.0.1")
COURSERA_TEACH_URL = os.environ.get(
    "COURSERA_TEACH_URL",
    "https://www.coursera.org/admin/simplilearn/home/courses",
)

DATA_DIR.mkdir(parents=True, exist_ok=True)
MERGED_VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
