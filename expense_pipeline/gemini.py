"""Gemini client that respects the request limit and recovers from temporary errors."""

import logging
import random
import time
from collections.abc import Callable

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 6
MAX_BACKOFF_SECONDS = 60
REQUEST_TIMEOUT_MS = 60_000


class AIServiceError(Exception):
    """The AI model did not return a usable answer."""


class AIConfigurationError(Exception):
    """The API key or model is wrong, so every request would fail."""


class RateLimiter:
    """Spaces requests evenly, so no one-minute window can exceed the limit."""

    def __init__(
        self,
        requests_per_minute: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._interval = 60 / requests_per_minute
        self._clock = clock
        self._sleep = sleep
        self._next_request_at = 0.0

    def wait(self) -> None:
        delay = self._next_request_at - self._clock()
        if delay > 0:
            self._sleep(delay)
        self._next_request_at = self._clock() + self._interval


class GeminiClient:
    def __init__(
        self,
        client: genai.Client,
        model: str,
        rate_limiter: RateLimiter,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self._client = client
        self._rate_limiter = rate_limiter
        self._sleep = sleep

    def generate[T: BaseModel](self, instructions: str, content: str, schema: type[T]) -> T:
        """Return the model's answer as a validated `schema` instance."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._rate_limiter.wait()
            try:
                return self._request(instructions, content, schema)
            except (errors.APIError, httpx2.TransportError, ValidationError) as error:
                if _is_configuration_error(error):
                    raise AIConfigurationError(str(error)) from error
                if not _is_temporary(error):
                    raise AIServiceError(f"AI request failed: {error}") from error
                if attempt == MAX_ATTEMPTS:
                    raise AIServiceError(f"AI request failed {attempt} times: {error}") from error
                delay = min(2**attempt, MAX_BACKOFF_SECONDS) + random.uniform(0, 1)
                logger.warning(
                    "Temporary AI error (%s), attempt %d of %d, retrying in %.0f s",
                    getattr(error, "code", type(error).__name__), attempt, MAX_ATTEMPTS, delay,
                )
                self._sleep(delay)
        raise AssertionError("unreachable")

    def _request[T: BaseModel](self, instructions: str, content: str, schema: type[T]) -> T:
        response = self._client.models.generate_content(
            model=self.model,
            contents=content,
            config=types.GenerateContentConfig(
                system_instruction=instructions,
                response_mime_type="application/json",
                response_json_schema=schema.model_json_schema(),
                temperature=0,
            ),
        )
        return schema.model_validate_json(response.text or "")


def create_gemini_client(api_key: str, model: str, requests_per_minute: int) -> GeminiClient:
    # SDK retries are disabled so that every attempt passes through our rate limiter.
    http_options = types.HttpOptions(
        timeout=REQUEST_TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)
    )
    client = genai.Client(api_key=api_key, http_options=http_options)
    return GeminiClient(client, model, RateLimiter(requests_per_minute))


def _is_temporary(error: Exception) -> bool:
    if isinstance(error, errors.APIError):
        # An exhausted daily quota is also a 429, but waiting a minute does not help.
        return error.code in RETRYABLE_STATUS_CODES and "PerDay" not in str(error)
    return True  # Network failure or a malformed answer.


def _is_configuration_error(error: Exception) -> bool:
    return isinstance(error, errors.APIError) and (
        error.code in {401, 403, 404} or "API_KEY_INVALID" in str(error)
    )
