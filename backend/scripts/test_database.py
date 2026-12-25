"""Provision and remove a uniquely named PostgreSQL schema for final tests."""
import argparse
import json
import re
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from src.config import DATABASE_URL

SCHEMA_PREFIX = "twiggy_test_"
SCHEMA_PATTERN = re.compile(r"^twiggy_test_[0-9a-f]{12}$")


def _quote_schema(connection, schema: str) -> str:
    if not SCHEMA_PATTERN.fullmatch(schema):
        raise ValueError("Refusing to use a schema outside the generated test namespace.")
    return connection.dialect.identifier_preparer.quote(schema)


def provision() -> dict[str, str]:
    url = make_url(DATABASE_URL)
    if url.get_backend_name() != "postgresql":
        raise ValueError("Final tests require PostgreSQL; no test schema was created.")

    schema = f"{SCHEMA_PREFIX}{uuid.uuid4().hex[:12]}"
    engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    try:
        with engine.begin() as connection:
            connection.execute(text(f"CREATE SCHEMA {_quote_schema(connection, schema)}"))
    finally:
        engine.dispose()

    isolated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
    return {"schema": schema, "database_url": isolated_url.render_as_string(hide_password=False)}


def seed() -> dict[str, int]:
    from src.db import create_tables
    from src.seed import seed_catalog

    create_tables()
    with __import__("src.db", fromlist=["SessionLocal"]).SessionLocal() as db:
        restaurants, dishes = seed_catalog(db)
    return {"restaurants": restaurants, "dishes": dishes}


def drop(schema: str) -> None:
    url = make_url(DATABASE_URL)
    if url.get_backend_name() != "postgresql":
        raise ValueError("Refusing to drop a test schema using a non-PostgreSQL URL.")
    engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    try:
        with engine.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {_quote_schema(connection, schema)} CASCADE"))
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser()
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("provision")
    actions.add_parser("seed")
    remove = actions.add_parser("drop")
    remove.add_argument("--schema", required=True)
    args = parser.parse_args()

    if args.action == "provision":
        result = provision()
    elif args.action == "seed":
        result = seed()
    else:
        drop(args.schema)
        result = {"dropped_schema": args.schema}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
