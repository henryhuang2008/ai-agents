import re

from rank_bm25 import BM25Okapi

from ..catalog.tools import TOOL_CATALOG


CATALOG_TEXT = {
    tool_obj.name: (
        f"{tool_obj.name.replace('_', ' ')} "
        f"{tool_obj.description or ''}"
    )
    for tool_obj in TOOL_CATALOG
}

_corpus = [text.lower().split() for text in CATALOG_TEXT.values()]
_bm25 = BM25Okapi(_corpus)
_names = list(CATALOG_TEXT)


def _strip_order_id(text: str) -> str:
    return re.sub(r"\bORD-\d+\b", "", text, flags=re.IGNORECASE)


def retrieve_tools(query: str, limit: int = 3, cutoff: float = 1.0) -> list[str]:
    clean_query = _strip_order_id(query)
    scores = _bm25.get_scores(clean_query.lower().split())
    ranked = sorted(zip(_names, scores), key=lambda item: item[1], reverse=True)
    relevant = [name for name, score in ranked[:limit] if score >= cutoff]
    return relevant
