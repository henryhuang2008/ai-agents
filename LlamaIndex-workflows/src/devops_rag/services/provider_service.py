from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langchain_deepseek import ChatDeepSeek
    from llama_index.embeddings.langchain import LangchainEmbedding


class ProviderResponseError(RuntimeError):
    pass


class ProviderService:
    def __init__(self, timeout_seconds: float) -> None:
        self._timeout_seconds = timeout_seconds

    async def check_chat(self, client: ChatDeepSeek) -> None:
        async with asyncio.timeout(self._timeout_seconds):
            response = await client.ainvoke(
                "What does OOMKilled indicate for a Kubernetes container?"
            )
        if not response.content:
            raise ProviderResponseError("DeepSeek returned an empty response.")

    async def check_embeddings(self, client: LangchainEmbedding) -> int:
        # The title is from the official Kubernetes resource management documentation.
        text = "Resource Management for Pods and Containers"
        async with asyncio.timeout(self._timeout_seconds):
            embedding = await asyncio.to_thread(client.get_text_embedding, text)
        if not embedding:
            raise ProviderResponseError("Bailian returned an empty embedding.")
        return len(embedding)
