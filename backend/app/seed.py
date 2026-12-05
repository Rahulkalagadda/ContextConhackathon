"""CLI entrypoint to seed local SQLite database with Phase 1 fixtures.

Usage (from `backend/`):
    python -m app.seed
"""

from __future__ import annotations

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db
from app.core.logging import configure_logging, get_logger
from app.services.seed import seed_database


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("app.seed")

    init_db()
    session_factory = get_session_factory()
    with session_factory() as session:
        summary = seed_database(session, settings.fixtures_dir, only_if_empty=False)

    logger.info("Manual seed command completed", extra={"summary": summary.__dict__})


if __name__ == "__main__":
    main()
