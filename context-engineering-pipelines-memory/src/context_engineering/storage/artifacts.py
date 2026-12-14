"""Content-addressed local files with scoped PostgreSQL metadata and integrity checks."""

from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from psycopg.types.json import Jsonb

from context_engineering.contracts import ArtifactReference, stable_id
from context_engineering.storage.postgres import task_key


class ArtifactIntegrityError(RuntimeError):
    pass


class ArtifactStore:
    def __init__(self, database, root):
        self.connection = database.connection
        self.root = Path(root).resolve()

    def _path(self, relative_path):
        path = (self.root / relative_path).resolve()
        if not path.is_relative_to(self.root):
            raise ArtifactIntegrityError("artifact path escapes its storage root")
        return path

    def put(self, identity, result):
        raw = json.dumps(result, ensure_ascii=False, sort_keys=True).encode("utf-8")
        digest = sha256(raw).hexdigest()
        artifact_id = stable_id("art", identity, digest)
        reference = ArtifactReference(
            artifact_id=artifact_id, relative_path=f"{artifact_id[:12]}/{artifact_id}.json",
            content_hash=digest, byte_count=len(raw),
        )
        path = self._path(reference.relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if path.read_bytes() != raw:
                raise ArtifactIntegrityError("existing artifact content does not match its ID")
        else:
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as handle:
                    temporary = Path(handle.name)
                    handle.write(raw)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        self.connection.execute(
            """INSERT INTO context_memory.artifacts(owner_id,project_id,thread_id,task_id,artifact_id,metadata)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (*task_key(identity), artifact_id, Jsonb(reference.model_dump(mode="json"))),
        )
        return reference

    def reference(self, identity, artifact_id):
        row = self.connection.execute(
            """SELECT metadata FROM context_memory.artifacts
            WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s) AND artifact_id=%s""",
            (*task_key(identity), artifact_id),
        ).fetchone()
        if row is None:
            raise ArtifactIntegrityError("artifact does not exist in this task scope")
        return ArtifactReference.model_validate(row["metadata"])

    def read(self, identity, artifact_id):
        reference = self.reference(identity, artifact_id)
        try:
            raw = self._path(reference.relative_path).read_bytes()
        except OSError:
            raise ArtifactIntegrityError("artifact file is unavailable") from None
        if len(raw) != reference.byte_count or sha256(raw).hexdigest() != reference.content_hash:
            raise ArtifactIntegrityError("artifact integrity check failed")
        return json.loads(raw)
