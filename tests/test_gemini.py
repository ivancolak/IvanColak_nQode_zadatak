from types import SimpleNamespace

import pytest
from google.genai import errors
from pydantic import BaseModel

from expense_pipeline.gemini import AIServiceError, GeminiClient, RateLimiter


class Answer(BaseModel):
    value: int


class FakeTime:
    def __init__(self):
        self.now = 100.0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeModels:
    """Returns or raises the given outcomes, one per request."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)

    def generate_content(self, **_):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


def api_error(code, message="error"):
    return errors.APIError(code, {"error": {"code": code, "message": message}})


def make_client(models):
    time = FakeTime()
    limiter = RateLimiter(12, clock=time.clock, sleep=time.sleep)
    return GeminiClient(SimpleNamespace(models=models), "test-model", limiter, sleep=time.sleep)


def test_requests_are_spaced_to_respect_the_limit():
    time = FakeTime()
    limiter = RateLimiter(12, clock=time.clock, sleep=time.sleep)

    for _ in range(3):
        limiter.wait()

    assert time.now == 110.0  # first request at once, then two 5 s gaps


def test_recovers_from_temporary_errors():
    client = make_client(FakeModels(api_error(429), api_error(503), '{"value": 7}'))

    assert client.generate("", "", Answer).value == 7


@pytest.mark.parametrize("error", [api_error(400), api_error(429, "GenerateRequestsPerDay")])
def test_does_not_retry_permanent_errors(error):
    models = FakeModels(error, '{"value": 7}')

    with pytest.raises(AIServiceError):
        make_client(models).generate("", "", Answer)
    assert len(models.outcomes) == 1
