import os, json, re, time, logging
from datetime import datetime, timezone
from pathlib import Path
from tracemalloc import start
import requests
from dotenv import load_dotenv

### CONFIGURATING YOUR ENVIRONMENT VARIABLES
load_dotenv()

BASE_URL = os.getenv("AUDIT_LOG_BASE_URL", "").rstrip("/")
OAUTH_URL = os.getenv("OAUTH_URL", "").rstrip("/")

CLIENT_ID = os.getenv("CLIENT_ID", "")
CLIENT_SECRET = os.getenv("CLIENT_SECRET", "")

TIME_FROM = os.getenv("TIME_FROM", "")
TIME_TO = os.getenv("TIME_TO", "")
CATEGORY = os.getenv("CATEGORY", "").strip()

API_ENDPOINT = f"{BASE_URL}/auditlog/v2/auditlogrecords"

EXPORT_DIR = Path("exports")
EXPORT_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger(__name__)

### VALIDATE ENVIRONMENT AND CONFIGURATIONS

def validate_config():
    missing = []
    required = {
        "AUDIT_LOG_BASE_URL": BASE_URL,
        "OAUTH_URL": OAUTH_URL,
        "CLIENT_ID": CLIENT_ID,
        "CLIENT_SECRET": CLIENT_SECRET
    }

    for name, value in required.items():
        if not value:
            missing.append(name)

    if missing:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing)}"
        )

    if bool(TIME_FROM) != bool(TIME_TO):
        raise ValueError(
            "Both TIME_FROM and TIME_TO must be provided!"
        )

    if TIME_FROM AND TIME_TO:
        start = datetime.strptime(
            TIME_FROM, "%Y-%m-%dT%H:%M:%S"
        ).replace(tzinfo=timezone.utc)
        end = datetime.strptime(
            TIME_TO, "%Y-%m-%dT%H:%M:%S"
        )

        if start >= end:
            raise ValueError(
                "TIME_FROM must be earlier than TIME_TO!"
            )

### GENERATE THE OAUTH TOKEN

def get_access_token():
    token_url = f"{OAUTH_URL}/oauth/token"
    logger.info("Requesting access token from OAuth server...")

    response = requests.post(
        token_url,
        auth={CLIENT_ID, CLIENT_SECRET},
        data={
            "grant_type": "client_credentials",
        }
        timeout=30
    )
    response.raise_for_status()
    token_data = response.json()

    access_token = token_data.get("access_token")
    if not access_token:
        raise RunTimeError(
            "OAuth response did not contain an access token!"
        )

    logger.info("Access token obtained successfully.")

    return access_token
