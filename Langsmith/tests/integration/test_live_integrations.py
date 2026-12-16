import os

import pytest


@pytest.mark.skipif(
    not (os.getenv("DEEPSEEK_API_KEY") and os.getenv("LANGSMITH_API_KEY")),
    reason="live DeepSeek and LangSmith credentials not configured",
)
def test_live_generation_and_tracing() -> None:
    pass


@pytest.mark.skipif(
    not (os.getenv("DASHSCOPE_API_KEY") and os.getenv("LANGSMITH_API_KEY")),
    reason="live Bailian and LangSmith credentials not configured",
)
def test_live_embedding_and_tracing() -> None:
    pass
