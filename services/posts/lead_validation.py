import re
import unicodedata


# Preencher conforme a regra de negocio evoluir.
FORBIDDEN_TERMS: tuple[str, ...] = ()

REEL_TEXT_FIELDS = (
    "caption",
    "text",
    "title",
    "description",
    "alt",
    "ownerUsername",
)


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    without_accents = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )

    return without_accents.lower()


def get_reel_text(reel: dict) -> str:
    text_parts = []

    for field in REEL_TEXT_FIELDS:
        value = reel.get(field)

        if isinstance(value, str):
            text_parts.append(value)

    hashtags = reel.get("hashtags")

    if isinstance(hashtags, list):
        text_parts.extend(str(hashtag) for hashtag in hashtags)

    return " ".join(text_parts)


def contains_forbidden_term(
    text: str,
    forbidden_terms: tuple[str, ...] | None = None,
) -> bool:
    forbidden_terms = forbidden_terms if forbidden_terms is not None else FORBIDDEN_TERMS

    if not forbidden_terms:
        return False

    normalized_text = normalize_text(text)

    for term in forbidden_terms:
        normalized_term = normalize_text(term.strip())

        if not normalized_term:
            continue

        pattern = rf"(?<!\w){re.escape(normalized_term)}(?!\w)"

        if re.search(pattern, normalized_text):
            return True

    return False


def passes_forbidden_terms_filter(
    reel: dict,
    forbidden_terms: tuple[str, ...] | None = None,
) -> bool:
    return not contains_forbidden_term(
        get_reel_text(reel),
        forbidden_terms=forbidden_terms,
    )


def filter_reels_by_forbidden_terms(
    reels: list[dict],
    forbidden_terms: tuple[str, ...] | None = None,
) -> list[dict]:
    return [
        reel
        for reel in reels
        if passes_forbidden_terms_filter(reel, forbidden_terms=forbidden_terms)
    ]


def is_potential_lead(reel: dict) -> bool:
    return passes_forbidden_terms_filter(reel)
