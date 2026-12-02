from copy import deepcopy
import json
import asyncio
import math
import time
from email.utils import parsedate_to_datetime
import os
from typing import Any, Optional

import httpx
from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)
from pydantic import BaseModel, TypeAdapter

from src.schemas import contracts
from .LLM import LLM
from ..exceptions import (
    LLMResponseError,
    MissingApiKey,
    ProviderFailure,
)

load_dotenv()


_REQUEST_BUDGET = 90


def _retry_delay(headers: httpx.Headers) -> float | None:
    for name, scale in (("retry-after", 1), ("retry-after-ms", 0.001)):
        value = headers.get(name)
        if not value:
            continue
        try:
            delay = float(value) * scale
        except ValueError:
            try:
                delay = max(0, parsedate_to_datetime(value).timestamp() - time.time())
            except (ValueError, TypeError, OverflowError, OSError):
                continue
        if math.isfinite(delay) and delay >= 0:
            return delay
    return None


def _prepare_strict_schema(node: dict[str, Any]) -> None:
    node.pop("default", None)
    if node.get("type") == "object":
        node["additionalProperties"] = False
        node["required"] = list(node.get("properties", {}))
    for key in ("properties", "$defs"):
        for child in node.get(key, {}).values():
            _prepare_strict_schema(child)
    for key in ("anyOf", "oneOf", "allOf", "prefixItems"):
        for child in node.get(key, []):
            _prepare_strict_schema(child)
    if isinstance(node.get("items"), dict):
        _prepare_strict_schema(node["items"])


class OpenAICompatibleLLM(LLM):
    def __init__(
        self,
        model_name: str,
        base_url: str,
        api_key_env_var: str,
        response_schema: Optional[type[BaseModel]] = contracts.S4Out,
        api_key: Optional[str] = None,
        strict_schema: bool = True,
        allow_empty_key: bool = False,
    ):
        self.model_name = model_name
        self.base_url = base_url
        self.api_key_env_var = api_key_env_var
        self.response_schema = response_schema
        self.api_key = api_key
        self.strict_schema = strict_schema
        self.allow_empty_key = allow_empty_key

    def _resolve_api_key(self) -> str:
        key = self.api_key or os.getenv(self.api_key_env_var)
        if not key or not key.strip():
            if self.allow_empty_key:
                return "not-needed"
            raise MissingApiKey()
        return key

    async def _request(
        self,
        messages: list[dict[str, str]],
        response_format: Optional[dict[str, Any]],
    ):
        deadline = asyncio.get_running_loop().time() + _REQUEST_BUDGET
        key = self._resolve_api_key()

        async with AsyncOpenAI(
            api_key=key,
            base_url=self.base_url,
            timeout=60.0,
            max_retries=0,
        ) as client:
            for attempt in range(2):
                try:
                    kwargs: dict[str, Any] = {
                        "model": self.model_name,
                        "messages": messages,
                    }
                    if response_format is not None:
                        kwargs["response_format"] = response_format
                    return await client.chat.completions.create(**kwargs)
                except AuthenticationError as exc:
                    raise ProviderFailure("key_rejected") from exc
                except RateLimitError as exc:
                    body = exc.body if isinstance(exc.body, dict) else {}
                    error = body.get("error", body)
                    if isinstance(error, dict) and any(
                        error.get(field) in ("insufficient_quota", "billing_hard_limit_reached")
                        for field in ("code", "type")
                    ):
                        raise ProviderFailure("quota_exhausted") from exc
                    delay = _retry_delay(exc.response.headers)
                    reason = "rate_limit"
                    if delay is not None:
                        reason = f"rate_limit_until:{math.ceil(time.time() + delay)}"
                    wait = max(1, delay) if delay is not None else 2
                    if attempt or asyncio.get_running_loop().time() + wait + 1 >= deadline:
                        raise ProviderFailure(reason) from exc
                    await asyncio.sleep(wait)
                except BadRequestError as exc:
                    # Fallback to best-effort schema mode if strict mode is rejected
                    if (
                        attempt == 0
                        and response_format is not None
                        and response_format.get("json_schema", {}).get("strict") is True
                        and "json_schema" in str(exc).lower()
                    ):
                        response_format = {
                            "type": "json_schema",
                            "json_schema": {
                                **response_format["json_schema"],
                                "strict": False,
                            },
                        }
                        continue
                    raise ProviderFailure("provider_request") from exc
                except (InternalServerError, APIStatusError) as exc:
                    if isinstance(exc, APIStatusError) and exc.status_code not in (
                        500,
                        502,
                        503,
                        504,
                    ):
                        raise ProviderFailure("provider_request") from exc
                    if attempt:
                        raise ProviderFailure("provider_busy") from exc
                    await asyncio.sleep(1)

    def query(
        self,
        prompt: str,
        schema: Optional[type[BaseModel] | Any] = None,
        system_instruction: Optional[str] = None,
    ) -> str:
        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        response_format: Optional[dict[str, Any]] = None
        target_schema = schema or self.response_schema
        wrap_array = False
        if target_schema:
            json_schema = (
                deepcopy(target_schema)
                if isinstance(target_schema, dict)
                else TypeAdapter(target_schema).json_schema()
            )
            wrap_array = json_schema.get("type") == "array"
            if wrap_array:
                array_schema = dict(json_schema)
                definitions = array_schema.pop("$defs", {})
                json_schema = {"type": "object", "properties": {"items": array_schema},
                               "required": ["items"], "additionalProperties": False,
                               "$defs": definitions}
                messages.insert(0, {"role": "system", "content":
                                "Return the requested array inside a JSON object under the key items."})
            if self.strict_schema:
                _prepare_strict_schema(json_schema)
            schema_name = (
                target_schema.__name__
                if isinstance(target_schema, type)
                else "structured_output"
            )
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": self.strict_schema,
                    "schema": json_schema,
                },
            }

        try:
            response = asyncio.run(
                asyncio.wait_for(self._request(messages, response_format), timeout=_REQUEST_BUDGET)
            )
            text = response.choices[0].message.content if response.choices else None
            if not text:
                raise LLMResponseError(
                    f"{self.__class__.__name__} returned no content."
                )
            if wrap_array:
                try:
                    items = json.loads(text)["items"]
                    if not isinstance(items, list):
                        raise TypeError()
                except (ValueError, KeyError, TypeError) as exc:
                    raise LLMResponseError("Invalid plan array") from exc
                return json.dumps(items, ensure_ascii=False)
            return text
        except (TimeoutError, APITimeoutError, httpx.TimeoutException) as error:
            raise ProviderFailure("provider_timeout") from error
        except (APIConnectionError, httpx.TransportError) as error:
            raise ProviderFailure("network_unavailable") from error