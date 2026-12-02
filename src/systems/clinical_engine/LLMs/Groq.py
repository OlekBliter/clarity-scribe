from typing import Optional

from pydantic import BaseModel

from src.schemas import contracts
from src.systems.clinical_engine.LLMs.OpenAICompatibleLLM import OpenAICompatibleLLM


class Groq(OpenAICompatibleLLM):
    def __init__(
        self,
        model_name: str = "openai/gpt-oss-120b",
        response_schema: Optional[type[BaseModel]] = contracts.S4Out,
        api_key: Optional[str] = None,
        strict_schema: bool = True,
    ):
        super().__init__(
            model_name=model_name,
            base_url="https://api.groq.com/openai/v1",
            api_key_env_var="GROQ_API_KEY",
            response_schema=response_schema,
            api_key=api_key,
            strict_schema=strict_schema,
        )