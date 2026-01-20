"""Logging configuration using Loguru with unified Uvicorn/FastAPI log capture."""

import logging
import sys
from pathlib import Path

from loguru import logger


class InterceptHandler(logging.Handler):
    """Handler that routes standard library logging to Loguru.

    This allows capturing logs from Uvicorn, FastAPI, and other libraries
    that use the standard logging module.
    """

    def emit(self, record: logging.LogRecord) -> None:
        # Get corresponding Loguru level if it exists
        try:
            level = logger.level(record.levelname).name
        except ValueError:  # pragma: no cover
            level = record.levelno

        # Find caller from where originated the logged message
        frame, depth = logging.currentframe(), 2
        while (
            frame and frame.f_code.co_filename == logging.__file__
        ):  # pragma: no cover
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging(
    log_level: str = "INFO",
    log_dir: str = "logs",
    log_file: str = "app.log",
    rotation: str = "10 MB",
    retention: int = 5,
) -> None:
    """Configure Loguru logging with console and file outputs.

    Args:
        log_level: Minimum log level for console output (DEBUG, INFO, WARNING, ERROR).
        log_dir: Directory to store log files.
        log_file: Name of the log file.
        rotation: When to rotate the log file (e.g., "10 MB", "1 day").
        retention: Number of rotated log files to keep.
    """
    # Remove default Loguru handler
    logger.remove()

    # Customize level colors
    logger.level("INFO", color="<green>")

    # Console handler: colored output with level, time, location, message
    logger.add(
        sys.stdout,
        format=(
            "<level>{level: <8}</level> "
            "{time:YYYY-MM-DD HH:mm:ss} | "
            "{name}:{function}:{line} | "
            "{message}"
        ),
        level=log_level,
        colorize=True,
        backtrace=False,  # Don't extend trace beyond catching point
        diagnose=False,  # Don't show variable values (security + cleaner output)
        enqueue=True,  # Non-blocking writes via background thread
    )

    # File handler: JSON format for log aggregation systems
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    logger.add(
        log_path / log_file,
        level="DEBUG",
        rotation=rotation,
        retention=retention,
        enqueue=True,  # Non-blocking writes via background thread
        serialize=True,  # JSON format - each log entry on one line
        backtrace=False,
        diagnose=False,  # Prevent leaking sensitive variable values
    )

    # Intercept standard library logging (Uvicorn, FastAPI, etc.)
    logging.root.handlers = [InterceptHandler()]
    logging.root.setLevel(logging.DEBUG)

    # Ensure Uvicorn loggers propagate to root (and thus to InterceptHandler)
    for logger_name in ["uvicorn", "uvicorn.access", "uvicorn.error"]:
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True

    logger.info("Logging configured successfully")
