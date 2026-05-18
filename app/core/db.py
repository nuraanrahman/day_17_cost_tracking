# Async SQLAlchemy setup using SQLite via aiosqlite driver.
# aiosqlite lets SQLite work with Python's async/await so we never block the server.

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

# sqlite+aiosqlite:// tells SQLAlchemy to use SQLite with the async aiosqlite driver.
# The file data.db will be created in the project root when the server starts.
engine = create_async_engine("sqlite+aiosqlite:///./data.db")

# AsyncSessionLocal is a factory — call it to get a new DB session.
# expire_on_commit=False means we can still read object attributes after committing.
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """All SQLAlchemy table models inherit from this class."""
    pass


async def get_db():
    """
    FastAPI dependency that yields a DB session and closes it when done.
    Usage: db: AsyncSession = Depends(get_db)
    """
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    """
    Creates all tables defined in db_models.py if they don't exist yet.
    Called once at startup in main.py.
    """
    # Import here so Base.metadata knows about our Request model
    import app.models.db_models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
