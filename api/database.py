"""
Database connection module for the MRI Viewer API.

Provides async SQLite database connection using aiosqlite and SQLAlchemy.
Designed for lightweight, single-user/small-team deployment per VIEWER_ARCHITECTURE.md.

Usage:
    from database import get_db, init_db, engine

    # Initialize database (create tables)
    await init_db()

    # Use in FastAPI dependency injection
    async def endpoint(db: AsyncSession = Depends(get_db)):
        ...
"""

from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

# ==================== Configuration ====================

# Database file location (relative to api/ directory)
API_DIR = Path(__file__).parent.absolute()
PROJECT_ROOT = API_DIR.parent
DATABASE_DIR = PROJECT_ROOT / "data" / "viewer_db"
DATABASE_PATH = DATABASE_DIR / "viewer.db"

# SQLite URL for aiosqlite
DATABASE_URL = f"sqlite+aiosqlite:///{DATABASE_PATH}"


# ==================== SQLAlchemy Base ====================

class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy ORM models.

    All database models should inherit from this class to ensure
    proper table creation and metadata management.
    """

    pass


# ==================== Engine and Session Factory ====================

# Create async engine with SQLite-specific settings
engine = create_async_engine(
    DATABASE_URL,
    echo=False,  # Set to True for SQL query logging during development
    connect_args={"check_same_thread": False},  # Required for SQLite with async
)

# Session factory for creating database sessions
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Prevent lazy loading issues after commit
)


# ==================== Database Initialization ====================

async def init_db() -> None:
    """
    Initialize the database by creating all tables.

    Creates the database directory if it doesn't exist, then creates
    all tables defined in the ORM models.

    Should be called once at application startup.
    """
    # Ensure database directory exists
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    # Import models to register them with Base.metadata
    # This import must happen before create_all
    from models.database import Patient, Study, Series, Volume, SegmentationLabel  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    print(f"[database] Initialized database at {DATABASE_PATH}")


async def drop_all_tables() -> None:
    """
    Drop all tables in the database.

    WARNING: This destroys all data. Use only for testing or reset scenarios.
    """
    from models.database import Patient, Study, Series, Volume, SegmentationLabel  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    print("[database] All tables dropped")


# ==================== Dependency Injection ====================

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency for database session injection.

    Yields an async database session and ensures proper cleanup
    after the request completes.

    Usage:
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Item))
            return result.scalars().all()

    Yields:
        AsyncSession: Database session for the request lifecycle.
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# ==================== Utility Functions ====================

async def check_db_exists() -> bool:
    """
    Check if the database file exists.

    Returns:
        True if database file exists, False otherwise.
    """
    return DATABASE_PATH.exists()


def get_database_path() -> Path:
    """
    Get the path to the database file.

    Returns:
        Path object pointing to the SQLite database file.
    """
    return DATABASE_PATH
