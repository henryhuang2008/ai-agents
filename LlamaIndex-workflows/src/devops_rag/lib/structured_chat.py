from __future__ import annotations

from typing import TYPE_CHECKING

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from openai import APIError
from pydantic import BaseModel, ValidationError

from devops_rag.lib.providers import ProviderError, ProviderOutputError

if TYPE_CHECKING:
    from langchain_deepseek import ChatDeepSeek


def _validate_output[T: BaseModel](schema: type[T], result: object) -> T:
    try:
        return schema.model_validate(result)
    except ValidationError as error:
        raise ProviderOutputError(
            "DeepSeek returned invalid structured output."
        ) from error


async def invoke_structured[T: BaseModel](
    client: ChatDeepSeek,
    schema: type[T],
    system_prompt: str,
    user_prompt: str,
) -> T:
    runnable = client.with_structured_output(schema, method="json_mode")
    messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
    try:
        result = await runnable.ainvoke(messages)
    except (OutputParserException, ValidationError) as error:
        raise ProviderOutputError(
            "DeepSeek returned invalid structured output."
        ) from error
    except APIError as error:
        raise ProviderError(
            f"DeepSeek request failed: {type(error).__name__}"
        ) from error
    return _validate_output(schema, result)
