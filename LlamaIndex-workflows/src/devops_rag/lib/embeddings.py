from __future__ import annotations

import asyncio
from math import isfinite
from typing import TYPE_CHECKING

from requests.exceptions import RequestException

from devops_rag.lib.providers import ProviderError

if TYPE_CHECKING:
    from llama_index.core.base.embeddings.base import BaseEmbedding


async def embed_query(client: BaseEmbedding, text: str, dimensions: int) -> list[float]:
    try:
        vector = await asyncio.to_thread(client.get_query_embedding, text)
    except ValueError as error:
        raise ProviderError(f"Bailian query embedding failed: {error}") from error
    except (RequestException, TimeoutError) as error:
        raise ProviderError(
            f"Bailian query embedding failed: {type(error).__name__}"
        ) from error
    if len(vector) != dimensions or not all(isfinite(value) for value in vector):
        raise ProviderError("Bailian returned an invalid query embedding.")
    return vector
