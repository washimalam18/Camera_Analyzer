import os
import shutil

import urllib.request





# DATABASE SETTINGS Encrypted complete SQL Server connection string.
LOCAL_DB = "lsJ7qexi2tKJwlL46pU8+FFbQdwfZrkgmgePnbs/Nzl6qikM7Egt8dLTuNcOicMZFhnIHyU7XlG/tiemjqznr76uxdQEpEdIUu0yhbMs5UU9U6tC6yastS7j2fG7VeGDB/Zf/uJqCCl5DkQHPhWCcE5ImFtsZ6j+sFRAgfl9Ay/u4K81qJ1MKflAQmsWUBWw"
ABX_DB = ""
AGP_DB = ""

DB_ENCRYPTED_CONNECTION_STRING = LOCAL_DB







# PROJECT PATHS
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "models")
SNAPSHOT_DIR = os.path.join(BASE_DIR, "snapshots")
LOG_DIR = os.path.join(BASE_DIR, "logs")
YOLO_MODEL_PATH = os.path.join(MODEL_DIR,"yolo11s.pt")
FACE_MODEL_PATH = os.path.join(MODEL_DIR,"buffalo_l")
PPE_MODEL_PATH = os.path.join(MODEL_DIR,"ppe_yolo11s.pt")



PPE_MODEL_URL = (
    "https://huggingface.co/Hexmon/vyra-yolo-ppe-detection/"
    "resolve/0c77b4be598e9069f50db2acfecd4bf0acd72fc9/best.pt"
)
if not os.path.isfile(PPE_MODEL_PATH):
    urllib.request.urlretrieve(PPE_MODEL_URL, PPE_MODEL_PATH)


# Create required directories
os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(SNAPSHOT_DIR, exist_ok=True)

if os.path.exists(LOG_DIR):
    shutil.rmtree(LOG_DIR)


os.makedirs(LOG_DIR, exist_ok=True)




# SNAPSHOT SETTINGS
SNAPSHOT_ENTRY_DIR = os.path.join(SNAPSHOT_DIR, "entry")
SNAPSHOT_EXIT_DIR = os.path.join(SNAPSHOT_DIR, "exit")
SNAPSHOT_RESTRICTED_DIR = os.path.join(SNAPSHOT_DIR, "restricted_zone")

os.makedirs(SNAPSHOT_ENTRY_DIR, exist_ok=True)
os.makedirs(SNAPSHOT_EXIT_DIR, exist_ok=True)
os.makedirs(SNAPSHOT_RESTRICTED_DIR, exist_ok=True)



# LOGGING SETTINGS
LOG_FILE = os.path.join(LOG_DIR,"app.log")

