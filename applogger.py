import logging

# Centralize logging setup so the API and PDF generator share consistent output.
# Include timestamps and severity so failures can be located in the server logs.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s - %(message)s",
)
logger = logging.getLogger("consultant-dashboard")