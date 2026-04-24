import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

LLM_MODEL = os.getenv("LLM_MODEL", "gemini-2.5-pro")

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
    os.path.join(os.getcwd(), 'test_logs', 'serverA'),
    os.path.join(os.getcwd(), 'test_logs', 'serverB')
]

BLACKLIST = ["systemd", "sshd", "docker"]

MINIMUM_CONFIDENCE_SCORE = 80.0