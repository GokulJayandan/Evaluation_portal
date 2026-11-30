"""Run Alembic with the dedicated migration credential for release jobs."""

import os
from pathlib import Path


def main() -> None:
    migration_url = os.environ.get("MIGRATION_DATABASE_URL", "").strip()
    if not migration_url:
        raise SystemExit("Set MIGRATION_DATABASE_URL for release migrations; runtime credentials are not used.")

    # Alembic prefers MIGRATION_DATABASE_URL directly. Keep APP_DATABASE_URL set
    # for tools or hooks that consume the conventional application setting.
    os.environ["APP_DATABASE_URL"] = migration_url

    from alembic import command
    from alembic.config import Config

    config_path = Path(__file__).resolve().parent.parent / "alembic.ini"
    command.upgrade(Config(str(config_path)), "head")


if __name__ == "__main__":
    main()
