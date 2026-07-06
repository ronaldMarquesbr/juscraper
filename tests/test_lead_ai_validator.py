import json
import logging

import pytest

from services.posts.lead_ai_validator import (
    CommentLeadCandidate,
    LeadAIProvider,
    LeadAIProviderError,
    LeadAIProviderConfigurationError,
    LeadAIProviderQuotaError,
    CommentLeadAssessment,
    OpenRouterLeadAIProvider,
    RotatingLeadAIValidator,
    parse_assessments,
)


class FakeProvider(LeadAIProvider):
    def __init__(
        self,
        name,
        actions,
        has_recurring_quota=True,
    ):
        self.name = name
        self.actions = list(actions)
        self.has_recurring_quota = has_recurring_quota
        self.calls = 0

    def evaluate_batch(self, candidates):
        self.calls += 1
        action = self.actions.pop(0)

        if action == "quota":
            raise LeadAIProviderQuotaError("quota exceeded")

        if action == "config":
            raise LeadAIProviderConfigurationError("model not found")

        if action == "success":
            return [
                CommentLeadAssessment(
                    external_id=candidate.external_id,
                    is_potential_lead=True,
                )
                for candidate in candidates
            ]

        raise AssertionError(f"Unknown fake action: {action}")


def comment(comment_id):
    return {
        "pk": comment_id,
        "text": f"comentario juridico {comment_id}",
        "user": {"username": "usuario"},
    }


def test_rotates_to_next_provider_after_quota_error():
    first_provider = FakeProvider("gemini", ["quota"])
    second_provider = FakeProvider("groq", ["success"])
    validator = RotatingLeadAIValidator([first_provider, second_provider])

    assessments = validator.evaluate_comments([comment("1")], batch_size=1)

    assert assessments == {"1": True}
    assert first_provider.calls == 1
    assert second_provider.calls == 1
    assert "gemini" in validator.provider_quota_exhausted_at


def test_failed_batch_is_conservative_and_preserves_previous_results(caplog):
    successful_provider = FakeProvider("gemini", ["success", "quota"])
    exhausted_provider = FakeProvider("groq", ["quota"])
    validator = RotatingLeadAIValidator(
        [successful_provider, exhausted_provider],
        quota_cooldown_seconds_by_provider={"gemini": 999, "groq": 999},
    )

    with caplog.at_level(logging.ERROR):
        assessments = validator.evaluate_comments(
            [comment("1"), comment("2")],
            batch_size=1,
        )

    assert assessments == {"1": True}
    assert validator.last_failed_external_ids == ["2"]
    assert "failed in all providers" in caplog.text


def test_recurring_provider_is_retried_after_cooldown():
    current_time = 1000

    def time_provider():
        return current_time

    provider = FakeProvider("gemini", ["quota", "success"], has_recurring_quota=True)
    validator = RotatingLeadAIValidator(
        [provider],
        quota_cooldown_seconds_by_provider={"gemini": 10},
        time_provider=time_provider,
    )

    assert validator.evaluate_comments([comment("1")]) == {}
    assert provider.calls == 1

    current_time = 1005
    assert validator.evaluate_comments([comment("2")]) == {}
    assert provider.calls == 1

    current_time = 1011
    assert validator.evaluate_comments([comment("3")]) == {"3": True}
    assert provider.calls == 2


def test_one_time_credit_provider_remains_exhausted_after_cooldown():
    current_time = 1000

    def time_provider():
        return current_time

    provider = FakeProvider("openai", ["quota", "success"], has_recurring_quota=False)
    validator = RotatingLeadAIValidator(
        [provider],
        quota_cooldown_seconds_by_provider={"openai": 10},
        time_provider=time_provider,
    )

    assert validator.evaluate_comments([comment("1")]) == {}
    assert provider.calls == 1

    current_time = 2000
    assert validator.evaluate_comments([comment("2")]) == {}
    assert provider.calls == 1


def test_parse_assessments_handles_markdown_json_fence():
    candidates = [CommentLeadCandidate(external_id="1", text="teste")]
    raw_text = """
```json
[{
  "id": "1",
  "is_potential_lead": true,
  "reason": "tema juridico",
  "category": "CONSUMER",
  "problem_description": "Produto comprado veio com defeito."
}]
```
"""

    assessments = parse_assessments(raw_text, candidates)

    assert assessments[0].external_id == "1"
    assert assessments[0].is_potential_lead is True
    assert assessments[0].reason == "tema juridico"
    assert assessments[0].category == "CONSUMER"
    assert assessments[0].problem_description == "Produto comprado veio com defeito."


def test_parse_assessments_logs_invalid_json(caplog):
    candidates = [CommentLeadCandidate(external_id="1", text="teste")]

    with caplog.at_level(logging.WARNING):
        with pytest.raises(json.JSONDecodeError):
            parse_assessments("not json", candidates)

    assert "Failed to parse lead AI response" in caplog.text


def test_openrouter_model_unavailable_is_configuration_error(caplog):
    provider = OpenRouterLeadAIProvider(api_key="token", model="removed:free")

    def raise_model_error(*args, **kwargs):
        raise LeadAIProviderError("model not found")

    provider._post_json = raise_model_error

    with caplog.at_level(logging.ERROR):
        with pytest.raises(LeadAIProviderConfigurationError):
            provider.evaluate_batch(
                [CommentLeadCandidate(external_id="1", text="teste")]
            )

    assert "model or route is unavailable" in caplog.text
