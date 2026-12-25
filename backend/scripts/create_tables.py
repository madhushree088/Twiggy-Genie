"""Create tables missing from the configured database without dropping data."""
from src.db import create_tables


if __name__ == "__main__":
    create_tables()
    print("Database tables are ready.")
