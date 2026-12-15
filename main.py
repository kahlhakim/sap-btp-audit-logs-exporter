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

### EXTRACTION OF RECORDS FROM API RESPONSE

def extract_records(payload):
    if isinstance(payload, list):
        return payload

    if isinstance(payload, dict):
        for key in ("records", "auditing", "value", "data"):
            if key in payload:
                records = payload[key]
                if isinstance(records, list):
                    return records
                if isinstance(records, dict):
                    return [records]
                raise ValueError(
                    f"Unexpected response structure under '{key}': {type(records)}"
                )
        return [payload]
    raise ValueError("Unexpected API response format!")

### EXTRACT PAGINATION HANDLE

def get_next_handle(response):
    paging_header = response.headers.get("Paging")
    if not paging_header:
        return None

    match = re.search(
        r"(?:^|[,;\s])handle\s*=\s*(.+?)\s*$",
        paging_header,
        flags=re.IGNORECASE
    )
    if match:
        return match.group(1).strip()

    return None

### RETRIEVE AUDIT LOG RECORDS

def fetch_audit_logs(access_token):
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json"
    }

    params = {}
    if TIME_FROM and TIME_TO:
        params["timeFrom"] = TIME_FROM
        params["timeTo"] = TIME_TO
    if CATEGORY:
        params["category"] = CATEGORY

    all_records = []
    next_handle = None

    logger.info("Starting to fetch audit logs...")
    page_number = 0
    while True:

        page_number += 1
        ## ON INITIAL REQUEST, WILL USE time/category filters
        ## Subsequent requests, will use returned page handle
        request_params = (
            params.copy() if page_number == 1 else {}
        )

        if next_handle:
            request_params["handle"] = next_handle

        logger.info(
            "Retrieving page %s...", page_number
        )

        for attempt in range(5):
            response = requests.get(
                API_ENDPOINT,
                headers=headers,
                params=request_params,
                timeout=30
            )
            if response.status_code == 429:
                if attempt == 4:
                    response.raise_for_status()

                wait_seconds = 2 ** (attempt + 1)
                logger.warning(
                    "Rate limited. Waiting %s seconds...", wait_seconds
                )

                time.sleep(wait_seconds)
                continue
            break

        if response.status_code == 204:
            logger.info("No more audit log records available.")
            break

        response.raise_for_status()
        payload = response.json()

        records = extract_records(payload)
        all_records.extend(records)
        logger.info(
            "Page %s: Retrieved %s records. Total: %s",
            page_number, len(records), len(all_records)
        )

        ## READ THE NEXT PAGE HANDLE IN RESPONSE HEADER
        next_handle = get_next_handle(response)
        if not next_handle:
            logger.info("Pagination is completed.")
            break

    return all_records

### EXPORT AUDIT LOGS INTO JSON FORMAT
def export_to_json(records):
    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%S")

    filename = f"btp_audit_logs_{timestamp}.json"
    filepath = EXPORT_DIR / filename

    export_data = {
        "export_metadata": {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "time_from": TIME_FROM or None,
            "time_to": TIME_TO or None,
            "category": CATEGORY or "ALL",
            "total_records": len(records)
        },"records": records
    }

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(export_data, f, ensure_ascii=False, indent=4)

    logger.info("JSON export completed.")
    logger.info("File: %s", filepath.resolve())
    logger.info("Total records exported: %s", len(records))

    return filepath

### RUN THE APPLICATION
def main():
    try:
        logger.info("=" * 50)
        logger.info("Starting BTP Audit Log Exporter...")
        logger.info("=" * 50)
        validate_config()

        access_token = get_access_token()
        records = fetch_audit_logs(access_token)
        filepath = export_to_json(records)

        logger.info("=" * 50)
        logger.info("Audit log export completed successfully!")
        logger.info("Exported file: %s", filepath)
        logger.info("=" * 50)
    except requests.exceptions.HTTPError as error:
        logger.error("HTTP API Error: %s", error)

        if error.response is not None:
            logger.error(
                "Response: %s",
                error.response.text[:1000]
            )
        raise

    except requests.exceptions.RequestException as error:
        logger.error("Connection Error: %s", error)
        raise

    except Exception as error:
        logger.exception("Export failed: %s", error)
        raise

if __name__ == "__main__":
    main()