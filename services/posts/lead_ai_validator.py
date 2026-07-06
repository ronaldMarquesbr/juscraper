import json
import logging
import os
import time
from dataclasses import dataclass
from typing import Any, Callable

from models.enums.lead_category import LeadCategory

try:
    import requests
except ImportError:
    requests = None

logger = logging.getLogger(__name__)

DEFAULT_LEAD_AI_BATCH_SIZE = 10
DEFAULT_PROVIDER_ORDER = ("gemini", "groq", "openrouter", "anthropic", "openai")
DEFAULT_QUOTA_COOLDOWN_SECONDS = 60 * 60
QUOTA_ERROR_TERMS = (
    "quota",
    "rate limit",
    "rate_limit",
    "insufficient_quota",
    "billing",
    "credit",
    "tokens",
)
MODEL_UNAVAILABLE_ERROR_TERMS = (
    "model not found",
    "model does not exist",
    "model is not available",
    "no endpoints found",
    "not a valid model",
    "not found for",
)


@dataclass(frozen=True)
class CommentLeadCandidate:
    external_id: str
    text: str
    author_username: str | None = None


@dataclass(frozen=True)
class CommentLeadAssessment:
    external_id: str
    is_potential_lead: bool
    reason: str | None = None
    category: str | None = None
    problem_description: str | None = None


LeadCandidate = CommentLeadCandidate
LeadPotentialAssessment = CommentLeadAssessment


class LeadAIProviderError(Exception):
    pass


class LeadAIProviderQuotaError(LeadAIProviderError):
    pass


class LeadAIProviderConfigurationError(LeadAIProviderError):
    pass


class LeadAIProvider:
    name: str
    # Gemini, Groq and OpenRouter have recurring free-tier limits. OpenAI and
    # Anthropic trial credits are one-time credits, so quota exhaustion should
    # remain permanent for the current process.
    has_recurring_quota = True

    def evaluate_batch(
        self,
        candidates: list[CommentLeadCandidate],
    ) -> list[CommentLeadAssessment]:
        raise NotImplementedError

    def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if requests is None:
            raise LeadAIProviderError("requests package is not installed")

        try:
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                params=params,
                timeout=60,
            )
        except requests.RequestException as error:
            raise LeadAIProviderError(str(error)) from error

        if response.status_code in {402, 429}:
            raise LeadAIProviderQuotaError(response.text)

        if response.status_code >= 400:
            response_text = response.text.lower()

            if any(term in response_text for term in QUOTA_ERROR_TERMS):
                raise LeadAIProviderQuotaError(response.text)

            raise LeadAIProviderError(response.text)

        return response.json()


class GeminiLeadAIProvider(LeadAIProvider):
    name = "gemini"
    has_recurring_quota = True

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def evaluate_batch(
        self,
        candidates: list[CommentLeadCandidate],
    ) -> list[CommentLeadAssessment]:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": build_prompt(candidates)}],
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }
        response = self._post_json(
            url,
            payload,
            params={"key": self.api_key},
        )
        text = response["candidates"][0]["content"]["parts"][0]["text"]

        return parse_assessments(text, candidates)


class OpenAILeadAIProvider(LeadAIProvider):
    name = "openai"
    has_recurring_quota = False

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def evaluate_batch(
        self,
        candidates: list[CommentLeadCandidate],
    ) -> list[CommentLeadAssessment]:
        payload = {
            "model": self.model,
            "input": [
                {
                    "role": "system",
                    "content": LEAD_ASSESSMENT_SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": build_prompt(candidates, include_system=False),
                },
            ],
            "temperature": 0,
        }
        response = self._post_json(
            "https://api.openai.com/v1/responses",
            payload,
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        text = extract_openai_text(response)

        return parse_assessments(text, candidates)


class AnthropicLeadAIProvider(LeadAIProvider):
    name = "anthropic"
    has_recurring_quota = False

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def evaluate_batch(
        self,
        candidates: list[CommentLeadCandidate],
    ) -> list[CommentLeadAssessment]:
        payload = {
            "model": self.model,
            "max_tokens": 2000,
            "temperature": 0,
            "system": LEAD_ASSESSMENT_SYSTEM_PROMPT,
            "messages": [
                {
                    "role": "user",
                    "content": build_prompt(candidates, include_system=False),
                }
            ],
        }
        response = self._post_json(
            "https://api.anthropic.com/v1/messages",
            payload,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
        )
        text = "".join(
            block.get("text", "")
            for block in response.get("content", [])
            if block.get("type") == "text"
        )

        return parse_assessments(text, candidates)


class GroqLeadAIProvider(LeadAIProvider):
    name = "groq"
    has_recurring_quota = True

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def evaluate_batch(
        self,
        candidates: list[CommentLeadCandidate],
    ) -> list[CommentLeadAssessment]:
        response = self._post_json(
            "https://api.groq.com/openai/v1/chat/completions",
            build_chat_completion_payload(self.model, candidates),
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        text = extract_chat_completion_text(response)

        return parse_assessments(text, candidates)


class OpenRouterLeadAIProvider(LeadAIProvider):
    name = "openrouter"
    has_recurring_quota = True

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def evaluate_batch(
        self,
        candidates: list[CommentLeadCandidate],
    ) -> list[CommentLeadAssessment]:
        try:
            response = self._post_json(
                "https://openrouter.ai/api/v1/chat/completions",
                build_chat_completion_payload(self.model, candidates),
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
        except LeadAIProviderError as error:
            if is_model_unavailable_error(str(error)):
                logger.error(
                    "OpenRouter model or route is unavailable: model=%s error=%s",
                    self.model,
                    error,
                )
                raise LeadAIProviderConfigurationError(str(error)) from error

            raise

        text = extract_chat_completion_text(response)

        return parse_assessments(text, candidates)


class RotatingLeadAIValidator:
    def __init__(
        self,
        providers: list[LeadAIProvider],
        quota_cooldown_seconds_by_provider: dict[str, int] | None = None,
        time_provider: Callable[[], float] | None = None,
    ) -> None:
        self.providers = providers
        self.current_provider_index = 0
        self.provider_quota_exhausted_at: dict[str, float] = {}
        self.quota_cooldown_seconds_by_provider = (
            quota_cooldown_seconds_by_provider or {}
        )
        self.time_provider = time_provider or time.time
        self.last_failed_external_ids: list[str] = []

    @classmethod
    def from_env(cls) -> "RotatingLeadAIValidator":
        providers_by_name = build_providers_from_env()
        provider_order = parse_provider_order(
            os.getenv("LEAD_AI_PROVIDER_ORDER"),
            default_order=DEFAULT_PROVIDER_ORDER,
        )
        providers = [
            providers_by_name[name]
            for name in provider_order
            if name in providers_by_name
        ]
        cooldowns = {
            provider.name: get_provider_quota_cooldown_seconds(provider.name)
            for provider in providers
        }

        return cls(
            providers,
            quota_cooldown_seconds_by_provider=cooldowns,
        )

    def filter_potential_comments(
        self,
        comments: list[dict],
        batch_size: int = DEFAULT_LEAD_AI_BATCH_SIZE,
    ) -> list[dict]:
        if not comments:
            self.last_failed_external_ids = []
            return []

        if not self.providers:
            self.last_failed_external_ids = [
                get_comment_external_id(comment) for comment in comments
            ]
            return []

        assessments_by_external_id = self.evaluate_comments(
            comments,
            batch_size=batch_size,
        )

        return [
            comment
            for comment in comments
            if assessments_by_external_id.get(get_comment_external_id(comment), False)
        ]

    def filter_potential_leads(
        self,
        comments: list[dict],
        batch_size: int = DEFAULT_LEAD_AI_BATCH_SIZE,
    ) -> list[dict]:
        return self.filter_potential_comments(comments, batch_size=batch_size)

    def evaluate_comments(
        self,
        comments: list[dict],
        batch_size: int = DEFAULT_LEAD_AI_BATCH_SIZE,
    ) -> dict[str, bool]:
        assessments_by_external_id = self.assess_comments(
            comments,
            batch_size=batch_size,
        )

        return {
            external_id: assessment.is_potential_lead
            for external_id, assessment in assessments_by_external_id.items()
        }

    def assess_comments(
        self,
        comments: list[dict],
        batch_size: int = DEFAULT_LEAD_AI_BATCH_SIZE,
    ) -> dict[str, CommentLeadAssessment]:
        assessments_by_external_id: dict[str, CommentLeadAssessment] = {}
        self.last_failed_external_ids = []

        for batch in chunk_list(comments, batch_size):
            candidates = [build_candidate(comment) for comment in batch]

            try:
                assessments = self._evaluate_batch_with_rotation(candidates)
            except LeadAIProviderError:
                failed_ids = [candidate.external_id for candidate in candidates]
                self.last_failed_external_ids.extend(failed_ids)
                logger.error(
                    "Lead AI batch failed in all providers; treating comments "
                    "as not approved: external_ids=%s",
                    failed_ids,
                )
                continue

            for assessment in assessments:
                assessments_by_external_id[assessment.external_id] = assessment

        return assessments_by_external_id

    def evaluate_reels(
        self,
        comments: list[dict],
        batch_size: int = DEFAULT_LEAD_AI_BATCH_SIZE,
    ) -> dict[str, bool]:
        return self.evaluate_comments(comments, batch_size=batch_size)

    def _evaluate_batch_with_rotation(
        self,
        candidates: list[CommentLeadCandidate],
    ) -> list[CommentLeadAssessment]:
        attempts = 0
        provider_count = len(self.providers)
        last_error: Exception | None = None

        while attempts < provider_count:
            provider = self.providers[self.current_provider_index]

            if self._is_provider_quota_exhausted(provider):
                self._rotate_provider()
                attempts += 1
                continue

            try:
                return provider.evaluate_batch(candidates)
            except LeadAIProviderQuotaError as error:
                self._mark_provider_quota_exhausted(provider)
                last_error = error
                self._rotate_provider()
                attempts += 1
            except LeadAIProviderConfigurationError as error:
                last_error = error
                self._rotate_provider()
                attempts += 1
            except LeadAIProviderError as error:
                last_error = error
                self._rotate_provider()
                attempts += 1
            except (KeyError, IndexError, json.JSONDecodeError) as error:
                logger.warning(
                    "Failed to parse lead AI response from provider=%s",
                    provider.name,
                    exc_info=True,
                )
                last_error = error
                self._rotate_provider()
                attempts += 1

        raise LeadAIProviderError(
            "No AI provider could evaluate the lead batch"
        ) from last_error

    def _mark_provider_quota_exhausted(self, provider: LeadAIProvider) -> None:
        self.provider_quota_exhausted_at[provider.name] = self.time_provider()
        logger.warning(
            "Marked lead AI provider as quota exhausted: provider=%s "
            "has_recurring_quota=%s",
            provider.name,
            provider.has_recurring_quota,
        )

    def _is_provider_quota_exhausted(self, provider: LeadAIProvider) -> bool:
        exhausted_at = self.provider_quota_exhausted_at.get(provider.name)

        if exhausted_at is None:
            return False

        if not provider.has_recurring_quota:
            return True

        elapsed = self.time_provider() - exhausted_at

        if elapsed >= self._quota_cooldown_seconds(provider):
            del self.provider_quota_exhausted_at[provider.name]
            logger.warning(
                "Retrying lead AI provider after quota cooldown: provider=%s",
                provider.name,
            )
            return False

        return True

    def _quota_cooldown_seconds(self, provider: LeadAIProvider) -> int:
        return self.quota_cooldown_seconds_by_provider.get(
            provider.name,
            DEFAULT_QUOTA_COOLDOWN_SECONDS,
        )

    def _rotate_provider(self) -> None:
        previous_provider = self.providers[self.current_provider_index].name
        self.current_provider_index = (
            self.current_provider_index + 1
        ) % len(self.providers)
        next_provider = self.providers[self.current_provider_index].name
        logger.warning(
            "Rotating lead AI provider: from=%s to=%s",
            previous_provider,
            next_provider,
        )


LEAD_ASSESSMENT_SYSTEM_PROMPT = """
Voce avalia comentarios de usuarios no Instagram para identificar leads juridicos.
Um lead potencial e um comentario em que a pessoa relata um problema juridico real
ou faz uma duvida concreta que possa virar atendimento.
Ignore elogios vazios, comentarios como "lindo", "top", "amei", marcacoes de
amigos, emojis soltos, piadas sem pedido de ajuda e comentarios sem contexto.
Quando marcar is_potential_lead=true, retorne tambem category com exatamente um
dos valores validos informados e problem_description como um resumo objetivo em
portugues, com 1-2 frases, sem copiar literalmente o comentario.
Responda apenas JSON valido, sem markdown.
""".strip()


def build_prompt(
    candidates: list[CommentLeadCandidate],
    include_system: bool = True,
) -> str:
    valid_categories = ", ".join(category.value for category in LeadCategory)
    payload = [
        {
            "id": candidate.external_id,
            "author_username": candidate.author_username,
            "comment_text": candidate.text,
        }
        for candidate in candidates
    ]
    instructions = """
Para cada comentario, responda se ele parece ser um lead juridico.
Considere positivo quando o usuario relata problema trabalhista, previdenciario,
consumerista, familiar ou outra demanda juridica concreta, ou quando faz uma
pergunta objetiva buscando orientacao juridica.
Considere negativo quando for elogio, emoji, marcacao de amigos, brincadeira,
comentario generico ou texto sem problema/demanda concreta.

Categorias validas para leads: {valid_categories}.

Formato obrigatorio:
[
  {{
    "id": "123",
    "is_potential_lead": true,
    "reason": "motivo curto",
    "category": "EMPLOYMENT",
    "problem_description": "Resumo objetivo do problema relatado."
  }}
]
""".strip().format(valid_categories=valid_categories)

    sections = []

    if include_system:
        sections.append(LEAD_ASSESSMENT_SYSTEM_PROMPT)

    sections.append(instructions)
    sections.append(json.dumps(payload, ensure_ascii=False))

    return "\n\n".join(sections)


def build_chat_completion_payload(
    model: str,
    candidates: list[CommentLeadCandidate],
) -> dict[str, Any]:
    return {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": LEAD_ASSESSMENT_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": build_prompt(candidates, include_system=False),
            },
        ],
        "temperature": 0,
    }


def build_candidate(comment: dict) -> CommentLeadCandidate:
    return CommentLeadCandidate(
        external_id=get_comment_external_id(comment),
        text=get_comment_text(comment),
        author_username=get_comment_author_username(comment),
    )


def get_comment_external_id(comment: dict) -> str:
    return str(comment.get("pk") or comment.get("id") or comment.get("media_id"))


def get_comment_text(comment: dict) -> str:
    text = comment.get("text")

    if isinstance(text, str):
        return text

    return ""


def get_comment_author_username(comment: dict) -> str | None:
    user = comment.get("user")

    if isinstance(user, dict):
        username = user.get("username")

        if isinstance(username, str):
            return username

    username = comment.get("author_username")

    if isinstance(username, str):
        return username

    return None


def parse_assessments(
    raw_text: str,
    candidates: list[CommentLeadCandidate],
) -> list[CommentLeadAssessment]:
    try:
        data = json.loads(strip_json_code_fence(raw_text))
    except json.JSONDecodeError:
        logger.warning("Failed to parse lead AI response as JSON", exc_info=True)
        raise

    if isinstance(data, dict):
        data = data.get("results", [])

    assessments_by_id = {
        str(item.get("id")): CommentLeadAssessment(
            external_id=str(item.get("id")),
            is_potential_lead=bool(item.get("is_potential_lead")),
            reason=item.get("reason"),
            category=item.get("category"),
            problem_description=item.get("problem_description"),
        )
        for item in data
        if isinstance(item, dict) and item.get("id") is not None
    }

    return [
        assessments_by_id.get(
            candidate.external_id,
            CommentLeadAssessment(
                external_id=candidate.external_id,
                is_potential_lead=False,
                reason="Missing AI assessment",
            ),
        )
        for candidate in candidates
    ]


def strip_json_code_fence(raw_text: str) -> str:
    text = raw_text.strip()

    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        return "\n".join(lines).strip()

    return text


def extract_openai_text(response: dict[str, Any]) -> str:
    if response.get("output_text"):
        return response["output_text"]

    text_parts = []

    for output in response.get("output", []):
        for content in output.get("content", []):
            if content.get("type") in {"output_text", "text"}:
                text_parts.append(content.get("text", ""))

    return "".join(text_parts)


def extract_chat_completion_text(response: dict[str, Any]) -> str:
    return response["choices"][0]["message"]["content"]


def build_providers_from_env() -> dict[str, LeadAIProvider]:
    providers: dict[str, LeadAIProvider] = {}

    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if gemini_api_key:
        providers["gemini"] = GeminiLeadAIProvider(
            api_key=gemini_api_key,
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        )

    groq_api_key = os.getenv("GROQ_API_KEY")
    if groq_api_key:
        providers["groq"] = GroqLeadAIProvider(
            api_key=groq_api_key,
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        )

    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
    if openrouter_api_key:
        providers["openrouter"] = OpenRouterLeadAIProvider(
            api_key=openrouter_api_key,
            model=os.getenv(
                "OPENROUTER_MODEL",
                "meta-llama/llama-3.3-70b-instruct:free",
            ),
        )

    anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
    if anthropic_api_key:
        providers["anthropic"] = AnthropicLeadAIProvider(
            api_key=anthropic_api_key,
            model=os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
        )

    openai_api_key = os.getenv("OPENAI_API_KEY")
    if openai_api_key:
        providers["openai"] = OpenAILeadAIProvider(
            api_key=openai_api_key,
            model=os.getenv("OPENAI_MODEL", "gpt-5-nano"),
        )

    return providers


def parse_provider_order(
    value: str | None,
    default_order: tuple[str, ...],
) -> list[str]:
    if not value:
        return list(default_order)

    return [
        provider_name.strip().lower()
        for provider_name in value.split(",")
        if provider_name.strip()
    ]


def get_provider_quota_cooldown_seconds(provider_name: str) -> int:
    provider_env_name = f"LEAD_AI_{provider_name.upper()}_QUOTA_COOLDOWN_SECONDS"
    configured_value = os.getenv(provider_env_name) or os.getenv(
        "LEAD_AI_QUOTA_COOLDOWN_SECONDS"
    )

    if not configured_value:
        return DEFAULT_QUOTA_COOLDOWN_SECONDS

    return max(0, int(configured_value))


def is_model_unavailable_error(error_message: str) -> bool:
    normalized_message = error_message.lower()

    return any(
        term in normalized_message for term in MODEL_UNAVAILABLE_ERROR_TERMS
    )


def chunk_list(items: list[dict], batch_size: int) -> list[list[dict]]:
    safe_batch_size = max(1, batch_size)

    return [
        items[index : index + safe_batch_size]
        for index in range(0, len(items), safe_batch_size)
    ]
