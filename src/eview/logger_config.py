import logging
import sys
import os

def setup_logger(name: str):
    """Expert-grade logging setup with consistent formatting."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        # Console Handler
        console_handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            '[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

        # File Handler (Optional but recommended for AIOps)
        if not os.path.exists("logs"):
            os.makedirs("logs")
        file_handler = logging.FileHandler("logs/aiops.log")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger
