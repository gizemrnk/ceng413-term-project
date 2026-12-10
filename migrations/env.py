"""Alembic environment used by Flask-Migrate (``flask db ...``).

Safety rules for this project (see docs/DATABASE.md):

* Online migrations run while holding a PostgreSQL advisory lock, so several
  replicas starting at the same time apply each migration exactly once; the
  others wait, then find the schema already at head and do nothing.
* Each migration runs in its own transaction (PostgreSQL has transactional
  DDL), so a failing migration is rolled back completely.
* ``lock_timeout`` keeps a migration from blocking application queries for long
  while it waits for a table lock.
"""

import logging
from logging.config import fileConfig

from alembic import context
from flask import current_app
from sqlalchemy import func, select

config = context.config

# Keep the application's own loggers enabled when migrations run in-process.
fileConfig(config.config_file_name, disable_existing_loggers=False)
logger = logging.getLogger("alembic.env")

# Fixed, project-specific key for pg_advisory_lock (any 64-bit integer works,
# it only has to be the same for every replica).
MIGRATION_LOCK_KEY = 4132026001
MIGRATION_LOCK_TIMEOUT = "15s"


def get_engine():
    return current_app.extensions["migrate"].db.engine


def get_metadata():
    target_db = current_app.extensions["migrate"].db
    if hasattr(target_db, "metadatas"):
        return target_db.metadatas[None]
    return target_db.metadata


def run_migrations_offline():
    """Emit SQL to stdout instead of running it (``flask db upgrade --sql``)."""
    url = get_engine().url.render_as_string(hide_password=True)
    context.configure(url=url, target_metadata=get_metadata(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    def process_revision_directives(context, revision, directives):
        # Do not create empty migration files when nothing changed.
        if getattr(config.cmd_opts, "autogenerate", False):
            script = directives[0]
            if script.upgrade_ops.is_empty():
                directives[:] = []
                logger.info("No changes in schema detected.")

    conf_args = dict(current_app.extensions["migrate"].configure_args)
    conf_args.setdefault("process_revision_directives", process_revision_directives)
    conf_args.setdefault("compare_type", True)
    conf_args.setdefault("transaction_per_migration", True)

    with get_engine().connect() as connection:
        is_postgres = connection.dialect.name == "postgresql"
        if is_postgres:
            # Session-level lock: held until released below or the connection
            # closes (also when the process crashes).
            connection.execute(select(func.pg_advisory_lock(MIGRATION_LOCK_KEY)))
            # Same as SET lock_timeout for this session, with the value bound as a
            # parameter instead of formatted into SQL text.
            connection.execute(
                select(func.set_config("lock_timeout", MIGRATION_LOCK_TIMEOUT, False))
            )
            connection.commit()
        try:
            context.configure(
                connection=connection,
                target_metadata=get_metadata(),
                **conf_args,
            )
            with context.begin_transaction():
                context.run_migrations()
            connection.commit()
        finally:
            if is_postgres:
                connection.rollback()
                connection.execute(select(func.pg_advisory_unlock(MIGRATION_LOCK_KEY)))
                connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
