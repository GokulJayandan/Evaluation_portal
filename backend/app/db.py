from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import get_settings, normalize_async_database_url

settings = get_settings()
engine = create_async_engine(
    normalize_async_database_url(settings.database_url),
    pool_size=10,
    max_overflow=5,
    pool_pre_ping=True,
    pool_timeout=10,
    pool_recycle=1800,
)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
