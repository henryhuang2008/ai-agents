"""Serialize catalog refresh and prepare compatible indexes before activating a snapshot."""

from .__main__ import REFRESH_LOCK, connect_catalog, load_current_content, summary
from .snapshot import authorized_context, publish


def refresh_catalog(root, *, directory=None, index_builder=None):
    target = directory or root / "data" / "catalog"
    with connect_catalog() as db:
        db.execute("SELECT pg_advisory_lock(%s)", (REFRESH_LOCK,))
        content = load_current_content(db, root)

        def prepare(snapshot):
            return {
                profile: index_builder.prepare(authorized_context(snapshot, content, profile))["index_version"]
                for profile in sorted(content["eligible"])
            }

        snapshot = publish(target, content, prepare=prepare if index_builder is not None else None)
        return {**summary(snapshot), "indexes": snapshot.get("indexes", {})}
