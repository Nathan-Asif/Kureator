"""Explicit local-development CLI to promote an existing user to platform_admin.

Usage (from services/api):
    .\\.venv\\Scripts\\python.exe scripts/promote_platform_admin.py --email dev@example.com
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.errors import ApiError
from app.modules.auth.service import promote_user_to_platform_admin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Promote an existing active user to platform_admin."
    )
    parser.add_argument(
        "--email",
        required=True,
        help="Email address of the existing registered user to promote.",
    )
    parser.add_argument(
        "--allow-production",
        action="store_true",
        help="Allow running when APP_ENV=production.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.app_env == "production" and not args.allow_production:
        print(
            "Refusing to run in production without --allow-production.",
            file=sys.stderr,
        )
        return 1

    session_factory = get_session_factory()
    with session_factory() as db:
        try:
            user = promote_user_to_platform_admin(db=db, email=args.email)
        except ApiError as exc:
            print(f"Error [{exc.code}]: {exc.message}", file=sys.stderr)
            return 1

    print(
        f"Promoted user {user.email} (id={user.id}) to platform_role={user.platform_role}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
