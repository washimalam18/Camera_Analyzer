import base64
import logging
import pyodbc
import json

from Crypto.Cipher import DES3
from Crypto.Hash import MD5
from Crypto.Util.Padding import unpad

from config.config import (DB_ENCRYPTED_CONNECTION_STRING,)


logger = logging.getLogger(__name__)



# PASSWORD / CONNECTION STRING DECRYPTION
def decrypt_password(b64_ciphertext: str) -> str:

    _LSCRYPTOKEY = "smg"

    _LBTVECTOR = bytes([240, 3, 45, 29, 0, 76, 173, 59])

    cipher_bytes = base64.b64decode(b64_ciphertext,validate=True)

    md5 = MD5.new()
    md5.update(_LSCRYPTOKEY.encode("ascii"))

    key_16 = md5.digest()
    key_24 = key_16 + key_16[:8]

    cipher = DES3.new(key_24, DES3.MODE_CBC, iv=_LBTVECTOR)

    decrypted = cipher.decrypt(cipher_bytes)

    decrypted = unpad(decrypted, 8)

    return decrypted.decode("ascii", errors="replace")


# BUILD ODBC CONNECTION STRING
def build_odbc_connection_string(conn_str: str) -> str:
    parts = {}

    for part in conn_str.split(";"):

        if "=" in part:

            key, value = part.split("=", 1)

            parts[key.strip().lower()] = value.strip()

    server_full = parts.get("server")
    database = parts.get("database")

    user = (parts.get("uid") or parts.get("user"))

    password = (parts.get("pwd") or parts.get("password"))

    if not server_full or not database or not user:

        raise ValueError("Database connection string is incomplete")

    return (
        f"DRIVER=ODBC Driver 17 for SQL Server;"
        f"SERVER={server_full};"
        f"DATABASE={database};"
        f"UID={user};"
        f"PWD={password or ''};"
        "TrustServerCertificate=yes;"
        "MARS_Connection=yes;"
        f"Connection Timeout={10};"
    )


# GET DATABASE CONNECTION
def get_db_connection():
    try:
        if not DB_ENCRYPTED_CONNECTION_STRING:
            raise ValueError("Encrypted database connection string is missing" )

        # decrypted_conn = decrypt_password(DB_ENCRYPTED_CONNECTION_STRING)
        decrypted_conn = "Server=192.168.0.200\\sqlexpress22,54274; Database=AxisGatepassWebDev; User=sa; pwd=2026@AISmiles; Connection Timeout=0;TrustServerCertificate=True;"

        # Build ODBC connection string
        odbc_conn = build_odbc_connection_string(decrypted_conn)
        # Connect to SQL Server
        conn = pyodbc.connect(odbc_conn, timeout=10)
        return conn

    except Exception:
        logger.exception("SQL Server connection failed")
        raise


# GET ALL CAMERAS
def get_all_cameras():
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        
        cursor.execute("EXEC Camera_All")
        columns = [column[0] for column in cursor.description]
        cameras = []
        for row in cursor.fetchall():
            camera = dict(zip(columns, row))

            # Integer fields
            camera["CameraID"] = int(camera["CameraID"] or 0)
            camera["CompanyID"] = int(camera["CompanyID"] or 0)
            camera["SiteID"] = int(camera["SiteID"] or 0)

            # String fields
            camera["CameraName"] = str(camera["CameraName"] or "")
            camera["CameraURL"] = str(camera["CameraURL"] or "")

            # Boolean fields
            camera["IsEnabled"] = bool(camera["IsEnabled"])
            camera["EnableFaceRecognition"] = bool(camera["EnableFaceRecognition"] or False)
            camera["EnableLineCrossing"] = bool(camera["EnableLineCrossing"] or False)
            camera["EnableRestrictedZone"] = bool(camera["EnableRestrictedZone"] or False)

            # JSON configuration fields
            camera["LineConfig"] = (
                json.loads(camera["LineConfig"])
                if camera["LineConfig"]
                else None
            )

            camera["RestrictedZoneConfig"] = (
                json.loads(camera["RestrictedZoneConfig"])
                if camera["RestrictedZoneConfig"]
                else None
            )

            cameras.append(camera)
        

        return cameras

    except Exception:
        logger.exception("Failed to retrieve camera configurations")
        raise

    finally:
        if conn is not None:
            conn.close()



