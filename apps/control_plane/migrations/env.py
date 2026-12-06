import importlib
import logging
import pkgutil

import asf_control_plane
from alembic import context
from asf_control_plane.db import Base, DatabaseSettings, create_db_engine
from asf_control_plane.dependencies import load_asf_env

# Importing each feature's entities registers its tables on Base.metadata.
for module in pkgutil.walk_packages(asf_control_plane.__path__, "asf_control_plane."):
    if module.name.endswith(".entities"):
        importlib.import_module(module.name)

logging.basicConfig(format="%(levelname)-5.5s [%(name)s] %(message)s")
logging.getLogger("alembic").setLevel(logging.INFO)


def database_url() -> str:
    """A URL set on the Alembic config wins over the environment and `.env`."""
    if explicit := context.config.get_main_option("sqlalchemy.url"):
        return explicit
    load_asf_env(".env")
    return DatabaseSettings.model_validate({}).url.get_secret_value()


if context.is_offline_mode():
    context.configure(url=database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_db_engine(database_url()).connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
