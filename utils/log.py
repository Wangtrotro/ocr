import logging
import sys
from pathlib import Path


def _setup_logger() -> logging.Logger:
    logger = logging.getLogger("app")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    fmt = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter(fmt))
    logger.addHandler(console)

    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    file_handler = logging.FileHandler(log_dir / "app.log", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter(fmt))
    logger.addHandler(file_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """获取带控制台+文件输出的 logger。"""
    base = _setup_logger()
    return base.getChild(name)
