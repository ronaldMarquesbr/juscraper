import logging
import re

from exceptions.business_exception import BusinessException
from models.enums.comment_status import CommentStatus
from models.enums.lead_category import LeadCategory
from models.enums.lead_status import LeadStatus
from models.enums.post_status import PostStatus
from models.post import Post
from repositories.comment_repository import CommentRepository
from services.comments.dtos.comment_validation_result import CommentValidationResult
from services.posts.lead_ai_validator import (
    DEFAULT_LEAD_AI_BATCH_SIZE,
    RotatingLeadAIValidator,
    get_comment_author_username,
    get_comment_external_id,
)


logger = logging.getLogger(__name__)


class CommentValidator:
    def __init__(
        self,
        comment_repository: CommentRepository,
        lead_ai_validator: RotatingLeadAIValidator | None = None,
    ):
        self.comment_repository = comment_repository
        self.lead_ai_validator = lead_ai_validator or RotatingLeadAIValidator.from_env()

    def is_already_processed(self, raw_comment):
        external_id = get_comment_external_id(raw_comment)
        return self.comment_repository.exists_finalized_by_external_id(external_id)

    def validate_post_status(self, post: Post) -> None:
        if PostStatus.is_processable(post.status):
            return

        post_status = post.status
        status = post_status.value if post_status else None

        raise BusinessException(
            f"Post {post.external_id} cannot be processed (status={status})"
        )

    def classify(self, raw_comment) -> CommentValidationResult:
        return self.classify_batch([raw_comment])[0]

    def classify_batch(
        self,
        raw_comments,
        batch_size=DEFAULT_LEAD_AI_BATCH_SIZE,
    ) -> list[CommentValidationResult]:
        results_by_external_id = {}
        ai_candidate_comments = []

        for raw_comment in raw_comments:
            external_id = get_comment_external_id(raw_comment)

            if not has_minimum_meaningful_text(raw_comment):
                results_by_external_id[external_id] = build_ignored_result(
                    "Comment is too short or empty"
                )
                continue

            ai_candidate_comments.append(raw_comment)

        assessments = self.lead_ai_validator.assess_comments(
            ai_candidate_comments,
            batch_size=batch_size,
        )

        for raw_comment in ai_candidate_comments:
            external_id = get_comment_external_id(raw_comment)
            assessment = assessments.get(external_id)

            if not assessment:
                results_by_external_id[external_id] = build_pending_ai_result(
                    "Unable to classify comment with AI providers"
                )
                continue

            status = (
                CommentStatus.CLASSIFIED
                if assessment.is_potential_lead
                else CommentStatus.IGNORED
            )
            lead = build_lead_payload(raw_comment, assessment)
            results_by_external_id[external_id] = CommentValidationResult(
                status=status,
                is_lead=assessment.is_potential_lead,
                reason=assessment.reason,
                model="rotating-lead-ai",
                lead=lead,
            )

        return [
            results_by_external_id[get_comment_external_id(raw_comment)]
            for raw_comment in raw_comments
        ]


def has_minimum_meaningful_text(raw_comment) -> bool:
    text = raw_comment.get("text")

    if not isinstance(text, str):
        return False

    text_without_mentions = re.sub(r"@\w+", " ", text)
    alphabetic_words = re.findall(
        r"\b[^\W\d_]{3,}\b",
        text_without_mentions,
        flags=re.UNICODE,
    )

    return bool(alphabetic_words)


def build_lead_payload(raw_comment, assessment) -> dict | None:
    if not assessment.is_potential_lead:
        return None

    category = parse_lead_category(assessment.category)
    problem_description = normalize_problem_description(
        assessment.problem_description
    )

    if not category or not problem_description:
        logger.warning(
            "AI marked comment as lead but returned invalid/missing category "
            "or problem description: external_id=%s category=%s",
            get_comment_external_id(raw_comment),
            assessment.category,
        )
        return None

    return {
        "name": None,
        "username": get_comment_author_username(raw_comment),
        "problem_description": problem_description,
        "category": category,
        "status": LeadStatus.NEW,
    }


def parse_lead_category(category: str | None) -> LeadCategory | None:
    if not category:
        return None

    try:
        return LeadCategory(category)
    except ValueError:
        return None


def normalize_problem_description(problem_description: str | None) -> str | None:
    if not isinstance(problem_description, str):
        return None

    normalized = problem_description.strip()

    return normalized or None


def build_ignored_result(reason: str) -> CommentValidationResult:
    return CommentValidationResult(
        status=CommentStatus.IGNORED,
        is_lead=False,
        reason=reason,
        model=None,
        lead=None,
    )


def build_pending_ai_result(reason: str) -> CommentValidationResult:
    return CommentValidationResult(
        status=CommentStatus.PENDING_AI,
        is_lead=False,
        reason=reason,
        model=None,
        lead=None,
    )
