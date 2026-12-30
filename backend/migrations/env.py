from alembic import context
from app.config import Settings
from app.database import database
from app.models import metadata

engine = database(Settings())
try:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata,
                          compare_type=True, compare_server_default=True)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()

