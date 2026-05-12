import os
from dotenv import load_dotenv
from eview.logger_config import setup_logger

load_dotenv()
logger = setup_logger("Config")

# AI Configuration
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "google") # "google" or "vertex"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
GOOGLE_CLOUD_REGION = os.getenv("GOOGLE_CLOUD_REGION", "us-central1")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-1.5-flash")

# Concurrency Model
CONCURRENCY_MODEL = "DYNAMIC" # "FIXED" or "DYNAMIC"

# InfluxDB Configuration
INFLUX_URL = os.getenv("INFLUX_URL", "http://localhost:8086")
INFLUX_TOKEN = os.getenv("INFLUX_TOKEN")
INFLUX_ORG = os.getenv("INFLUX_ORG")
INFLUX_BUCKET = os.getenv("INFLUX_BUCKET")


# Only actions affecting these paths will be allowed by the policy check.
WHITELISTED_CLEANUP_PATHS = [
    os.path.normcase(os.path.abspath("/data")),
    os.path.normcase(os.path.abspath("/var")),
    os.path.normcase(os.path.abspath("/data2")),
    os.path.normcase(os.path.join(os.getcwd(), 'test_logs'))
]

# Helper to check if a path is allowed
def is_path_allowed(path: str) -> bool:
    normalized_path = os.path.normcase(os.path.abspath(path))
    for allowed in WHITELISTED_CLEANUP_PATHS:
        if normalized_path.startswith(allowed):
            return True
    return False

BLACKLIST = ["systemd", "sshd", "docker"]

MINIMUM_CONFIDENCE_SCORE = 80.0