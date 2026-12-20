"""Alembic migration environment (Spec Section 7, Annex F)."""

from __future__ import annotations

import configparser
import os
from logging.config import fileConfig

import app.models  # noqa: F401
from alembic import context
from app.config import get_database_url, load_dotenv_if_present
from app.db import ensure_sqlite_parent_dir
from app.models.base import Base
from sqlalchemy import engine_from_config, pool

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Which database to migrate, in order: DATABASE_URL in the environment; a URL a caller set on the
# Alembic config; otherwise the application's own choice (.env, then the data-root default). The
# URL written in alembic.ini is never used on its own: it names a fixed D: file the app never uses.


def _url_in_ini_file() -> str | None:
    if config.config_file_name is None:
        return None
    parser = configparser.ConfigParser()
    parser.read(config.config_file_name, encoding="utf-8")
    return parser.get(config.config_ini_section, "sqlalchemy.url", fallback=None)


db_url = os.getenv("DATABASE_URL")
if not db_url and config.get_main_option("sqlalchemy.url") in {None, "", _url_in_ini_file()}:
    load_dotenv_if_present()
    db_url = get_database_url()
if db_url:
    config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url") or ""
    ensure_sqlite_parent_dir(url)
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url") or ""
    ensure_sqlite_parent_dir(url)
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
