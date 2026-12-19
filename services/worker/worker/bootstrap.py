import os
from pathlib import Path
import sys


def bootstrap_paths() -> Path:
    """Ensure services/api is importable and default .env is discoverable."""
    worker_root = Path(__file__).resolve().parents[1]
    repo_root = worker_root.parent.parent
    api_root = repo_root / "services" / "api"

    if str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))

    # If worker is started outside services/api and no .env exists in CWD,
    # load services/api/.env via python-dotenv without overriding explicit env vars.
    cwd_env = Path.cwd() / ".env"
    api_env = api_root / ".env"
    if not cwd_env.exists() and api_env.exists():
        try:
            from dotenv import load_dotenv

            load_dotenv(api_env, override=False)
        except ImportError:
            pass

    # Resolve relative STORAGE_ROOT against services/api if needed
    storage_root = os.environ.get("STORAGE_ROOT")
    if storage_root and not Path(storage_root).is_absolute():
        os.environ["STORAGE_ROOT"] = str((api_root / storage_root).resolve())
    elif not storage_root and (api_root / "storage").exists():
        os.environ.setdefault("STORAGE_ROOT", str((api_root / "storage").resolve()))

    return api_root
