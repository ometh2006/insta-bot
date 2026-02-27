import asyncio
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from config import Config
from utils.logger import setup_logger

logger = setup_logger(__name__)


def ensure_temp_dir() -> Path:
    path = Path(Config.TEMP_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def make_request_dir() -> Path:
    base = ensure_temp_dir()
    req_dir = base / str(uuid.uuid4())
    req_dir.mkdir(parents=True, exist_ok=True)
    return req_dir


def remove_dir(path: Path) -> None:
    try:
        shutil.rmtree(path, ignore_errors=True)
    except Exception as exc:
        logger.warning(f"Could not remove temp dir {path}: {exc}")


@asynccontextmanager
async def temp_directory():
    req_dir = await asyncio.to_thread(make_request_dir)
    try:
        yield req_dir
    finally:
        await asyncio.to_thread(remove_dir, req_dir)


def human_size(num_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num_bytes < 1024:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"
