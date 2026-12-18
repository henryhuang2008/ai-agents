"""Edit the settings below and run this script from the project environment."""

import asyncio
import json

from elasticsearch import ApiError, TransportError

from graph_rag.config import ConfigurationError, QueryFilters, RetrievalOptions, Settings
from graph_rag.llm.transport import ProviderError
from graph_rag.retrieval.answering import ask, format_answer
from graph_rag.storage.generations import CorpusError

QUESTION = (
    "Pump P-101 has high vibration after seal replacement. "
    "Which maintenance checks are documented and what site prerequisites apply?"
)
MODE = "combined"  # rag, graph_rag, combined
FILTERS = QueryFilters()
INDEX_PREFIX = "rag"
SHOW_DIAGNOSTICS = False


def main() -> None:
    try:
        settings = Settings()
        settings.retrieval = RetrievalOptions(
            **{**settings.retrieval.model_dump(), "mode": MODE, "filters": FILTERS}
        )
        answer, retrieval = asyncio.run(ask(settings, QUESTION, prefix=INDEX_PREFIX))
        print(format_answer(answer, retrieval))
        if SHOW_DIAGNOSTICS:
            print(json.dumps(retrieval.diagnostics, ensure_ascii=False, indent=2))
    except (ConfigurationError, CorpusError, ProviderError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
    except (ApiError, TransportError) as exc:
        raise SystemExit(f"Elasticsearch question failed ({type(exc).__name__}).") from None


if __name__ == "__main__":
    main()
