"""Official PostgreSQL Store, without an embedding index or vector extension."""

from contextlib import contextmanager
from langgraph.store.postgres import PostgresStore
from pydantic import TypeAdapter

from context_engineering.memory.models import MemoryRecord

RECORD = TypeAdapter(MemoryRecord)


class MemoryStore:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def namespace(scope, memory_type):
        return (scope.owner_id, scope.project_id, "memories", memory_type)

    def put(self, scope, memory_type, memory_id, envelope):
        self.store.put(self.namespace(scope, memory_type), memory_id, envelope, index=False)

    def delete(self, scope, memory_type, memory_id):
        self.store.delete(self.namespace(scope, memory_type), memory_id)

    def get(self, scope, memory_type, memory_id):
        item = self.store.get(self.namespace(scope, memory_type), memory_id)
        return item.value if item else None

    def scan(self, scope, memory_types=("episodic", "semantic", "procedural")):
        for kind in memory_types:
            offset = 0
            while True:
                page = self.store.search(self.namespace(scope, kind), limit=100, offset=offset)
                for item in page:
                    record = RECORD.validate_python(item.value["record"])
                    if record.scope != scope or record.memory_type != kind:
                        raise ValueError("stored memory scope/type does not match its namespace")
                    yield record, item.value
                if len(page) < 100:
                    break
                offset += len(page)


@contextmanager
def open_memory_store(settings):
    with PostgresStore.from_conn_string(settings.database_url.get_secret_value()) as store:
        store.setup()
        yield MemoryStore(store)
