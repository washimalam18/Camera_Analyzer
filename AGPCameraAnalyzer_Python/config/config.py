import os
import shutil





# DATABASE SETTINGS Encrypted complete SQL Server connection string.
DB_ENCRYPTED_CONNECTION_STRING = ("PASTE_YOUR_ENCRYPTED_CONNECTION_STRING_HERE")







# PROJECT PATHS
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "models")
SNAPSHOT_DIR = os.path.join(BASE_DIR, "snapshots")
LOG_DIR = os.path.join(BASE_DIR, "logs")
YOLO_MODEL_PATH = os.path.join(MODEL_DIR,"yolo11s.pt")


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

