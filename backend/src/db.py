from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from src.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables() -> None:
    """Create missing tables from the registered SQLAlchemy models; preserve data."""
    # Importing models registers each mapped table on Base.metadata.
    import src.models

    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS full_name TEXT NOT NULL DEFAULT ''"
        ))
        connection.execute(text(
            "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS favorite_cuisines TEXT[] NOT NULL DEFAULT '{}'"
        ))
        connection.execute(text(
            "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS favorite_dishes TEXT[] NOT NULL DEFAULT '{}'"
        ))
        connection.execute(text(
            "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS spice_preference TEXT"
        ))
        connection.execute(text(
            "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS food_preferences TEXT[] NOT NULL DEFAULT '{}'"
        ))
        participant_index = next(
            index for index in src.models.GroupOrderParticipant.__table__.indexes
            if index.name == "ix_group_order_participants_user_id"
        )
        participant_index.create(bind=connection, checkfirst=True)
