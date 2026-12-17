from collections.abc import AsyncIterator

import pytest_asyncio

from app.db.session import engine


@pytest_asyncio.fixture(scope="session", autouse=True)
async def dispose_async_engine() -> AsyncIterator[None]:
    """Menutup pool koneksi SQLAlchemy async secara bersih saat sesi pytest berakhir."""
    yield
    await engine.dispose()
