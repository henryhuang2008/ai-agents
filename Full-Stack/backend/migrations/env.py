import re

from alembic import context
from sqlalchemy import create_engine, pool, text

from app.core.config import get_settings
from db.models import Base

target_metadata = Base.metadata
url = get_settings().database_url.get_secret_value()

if context.is_offline_mode():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(
        url,
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": 5} if url.startswith("postgresql") else {},
    )
    with engine.connect() as connection:
        schema = context.get_x_argument(as_dictionary=True).get("schema")
        if schema:
            if not re.fullmatch(r"verify_[a-f0-9]{32}", schema):
                raise ValueError("Only generated migration verification schemas are supported")
            connection.execute(text(f'SET search_path TO "{schema}"'))
            connection.commit()
            connection.dialect.default_schema_name = schema
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
