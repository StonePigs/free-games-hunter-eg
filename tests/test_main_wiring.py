"""Regression test for the live Railway bug (2026-12-11): every command
and every scheduled scan crashed with ``TypeError: 'NoneType' object
is not callable`` because main.py did::

    from .database import init_db, session_factory
    await init_db(url)
    sf = session_factory  # still None — bound at import time!

``init_engine`` rebinds the ``session_factory`` name inside ``db.py``,
but the ``from .database import session_factory`` binding in main.py
keeps pointing at the import-time value (None). The dispatcher and the
scheduler both received None, so no handler and no scan ever touched
the database — while the bot kept polling and the middlewares silently
skipped their DB reads (``if session_factory is not None``).
"""
import pathlib

import pytest
from sqlalchemy import select

from telegram_free_games_bot.database import db as dbmod
from telegram_free_games_bot.database.models import User


@pytest.mark.asyncio
async def test_init_db_returns_working_factory(tmp_path):
    dbmod._engine = None
    dbmod._session_factory = None
    dbmod.engine = None
    dbmod.session_factory = None
    url = f"sqlite+aiosqlite:///{tmp_path}/wiring.db"
    result = await dbmod.init_db(url)
    assert result is not None, "init_db must return (engine, session_factory)"
    engine, sf = result
    assert engine is not None
    assert sf is not None, "session factory must not be None"
    assert callable(sf)
    # the factory must open a session that can actually query (tables exist)
    async with sf() as session:
        rows = list((await session.execute(select(User))).scalars().all())
        assert rows == []


def test_main_does_not_import_stale_session_factory():
    main_src = (pathlib.Path(__file__).parent.parent /
                "telegram_free_games_bot" / "main.py").read_text()
    for line in main_src.splitlines():
        stripped = line.strip()
        if stripped.startswith("from .database import"):
            names = stripped.split("import", 1)[1]
            assert "session_factory" not in names, \
                "main.py must not import session_factory (stale import-time binding); " \
                "use the factory init_db() returns"
    assert "_, sf = await init_db(" in main_src
