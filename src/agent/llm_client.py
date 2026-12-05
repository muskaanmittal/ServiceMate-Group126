
import os
import json

from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from google import genai
from google.genai import types

from src.utils.execution_logger import ExecutionLogger


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


class LLMError(RuntimeError):
    """Raised when an LLM request cannot be completed."""
    pass


class LLMClient:

    def __init__(
        self,
        model=None,
        temperature=0.2,
        logger=None,
        client=None
    ):

        self.model = model or os.getenv("GEMINI_MODEL")
        self.temperature = temperature
        self.logger = (
            logger if logger is not None
            else ExecutionLogger()
        )

        if not self.model:
            raise ValueError("GEMINI_MODEL is not configured")

        if client is not None:
            self.client = client
        else:
            api_key = os.getenv("GEMINI_API_KEY")

            if not api_key:
                raise ValueError(
                    "GEMINI_API_KEY is not configured"
                )

            self.client = genai.Client(api_key=api_key)

    @staticmethod
    def extract_usage(response):

        usage = getattr(response, "usage_metadata", None)

        return {
            "input_tokens": getattr(
                usage, "prompt_token_count", None
            ),
            "output_tokens": getattr(
                usage, "candidates_token_count", None
            ),
            "thinking_tokens": getattr(
                usage, "thoughts_token_count", None
            ),
            "cached_tokens": getattr(
                usage, "cached_content_token_count", None
            ),
            "total_tokens": getattr(
                usage, "total_token_count", None
            )
        }

    def generate(
        self,
        prompt,
        *,
        system_prompt=None,
        structured=False,
        response_schema=None,
        temperature=None,
        stage="respond",
        session_id=None,
        test_case_id=None
    ):

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt cannot be empty")

        config = {
            "temperature": (
                self.temperature
                if temperature is None
                else temperature
            )
        }

        if system_prompt:
            config["system_instruction"] = system_prompt

        if structured or response_schema is not None:
            config["response_mime_type"] = "application/json"

        if response_schema is not None:
            config["response_schema"] = response_schema

        usage = self.extract_usage(None)

        success = False
        error_type = None

        start_time = perf_counter()

        try:

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(**config)
            )

            usage = self.extract_usage(response)

            text = response.text

            if not text or not text.strip():
                raise LLMError("Model returned an empty response")

            parsed_data = None

            if structured or response_schema is not None:

                parsed_data = json.loads(text)

                if not isinstance(parsed_data, dict):
                    raise ValueError(
                        "Expected a JSON object"
                    )

            success = True

            result = {
                "success": True,
                "model": self.model,
                "text": text,
                "data": parsed_data,
                "usage": usage
            }

        except Exception as error:

            error_type = type(error).__name__

            raise LLMError(
                f"LLM request failed: {error_type}"
            ) from None

        finally:

            latency_ms = round(
                (perf_counter() - start_time) * 1000,
                3
            )

            self.logger.log_llm_call(
                model=self.model,
                stage=stage,
                input_tokens=usage["input_tokens"],
                output_tokens=usage["output_tokens"],
                thinking_tokens=usage["thinking_tokens"],
                cached_tokens=usage["cached_tokens"],
                total_tokens=usage["total_tokens"],
                latency_ms=latency_ms,
                success=success,
                session_id=session_id,
                error_type=error_type,
                test_case_id=test_case_id
            )

        result["latency_ms"] = latency_ms

        return result
