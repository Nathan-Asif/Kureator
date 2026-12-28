from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.database import Base, normalize_database_url
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.billing import models as _billing_models  # noqa: F401
from app.modules.clips import models as _clips_models  # noqa: F401
from app.modules.highlights import models as _highlights_models  # noqa: F401
from app.modules.media import models as _media_models  # noqa: F401
from app.modules.workspaces import models as _workspaces_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Resolve DATABASE_URL from application settings without hardcoding credentials."""
    settings = get_settings()
    return normalize_database_url(settings.database_url)


def include_object(object_, name, type_, reflected, compare_to):
    """Restrict Alembic inspection to public schema tables owned by Kureator."""
    if type_ == "table" and getattr(object_, "schema", None) not in (None, "public"):
        return False
    return True


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=False,
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_database_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=False,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
