"""Deterministic scoped filters and keywords. No embedding or model reranker."""

import json

from context_engineering.contracts import utc_now


def eligible(record, now):
    return (record.verification_status in {"verified", "user_stated"}
            and record.superseded_at is None and (record.expires_at is None or record.expires_at > now))


def rank_memories(records, query, *, now=None):
    now = now or utc_now()
    matches = []
    for record in records:
        if record.scope != query.scope or record.memory_type not in query.memory_types:
            continue
        if not eligible(record, now) or record.verification_status not in query.eligible_statuses:
            continue
        selectors = {name: getattr(query, name) for name in ("service", "fact_key", "symptom", "error_code")}
        if any(value is not None and str(getattr(record, key, "") or "").strip().casefold() != value.strip().casefold()
               for key, value in selectors.items()):
            continue
        haystack = json.dumps(record.model_dump(mode="json", exclude={
            "sources", "scope", "memory_id", "verification_status", "created_at", "updated_at", "verified_at", "observed_at",
            "expires_at", "superseded_at", "version", "supersedes_id",
        }), ensure_ascii=False).casefold()
        keywords = {word.casefold() for word in query.keywords}
        tags = {word.casefold() for word in query.tags}
        hits = sum(word in haystack for word in keywords) + len(tags & {tag.casefold() for tag in record.tags})
        if (keywords or tags) and not hits:
            continue
        score = (sum(value is not None for value in selectors.values()), hits,
                 record.verification_status == "verified", (record.observed_at or record.updated_at).timestamp())
        matches.append((score, record.memory_id, record))
    matches.sort(key=lambda item: item[1])
    matches.sort(key=lambda item: item[0], reverse=True)
    return [item[2] for item in matches[:query.limit]]
