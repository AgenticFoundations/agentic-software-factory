from alembic import context
from asf_project_runtime.workgraph.sqlite import Base

# The runtime passes the connection it opened; migrations run when it opens the work graph.
context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=Base.metadata,
    # SQLite alters a table by copying it.
    render_as_batch=True,
)
with context.begin_transaction():
    context.run_migrations()
