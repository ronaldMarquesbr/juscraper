from utils.date_utils import parse_iso_timestamp_to_date
from models.enums.platform import Platform
from models.enums.post_status import PostStatus
from models.post import PostCreate
from repositories.post_repository import PostRepository
from services.posts.lead_ai_validator import (
    DEFAULT_LEAD_AI_BATCH_SIZE,
    RotatingLeadAIValidator,
)
from services.posts.lead_validation import filter_reels_by_forbidden_terms


class ReelProcessor:
    def __init__(
        self,
        post_repository: PostRepository,
        lead_ai_validator: RotatingLeadAIValidator | None = None,
    ) -> None:
        self.post_repository = post_repository
        self.lead_ai_validator = lead_ai_validator or RotatingLeadAIValidator.from_env()
        self.last_failed_lead_ai_external_ids: list[str] = []

    def map_reel_to_create_post(self, reel):
        external_id = str(reel["id"])

        post_data = {
            "platform": Platform.INSTAGRAM,
            "external_id": external_id,
            "url": reel["url"],
            "author_username": reel["ownerUsername"],
            "status": PostStatus.PENDING,
        }

        timestamp = reel.get("timestamp")

        if timestamp:
            post_data["published_at"] = parse_iso_timestamp_to_date(timestamp)

        return PostCreate(**post_data)

    def get_eligible_reels(
        self,
        reels,
        ai_batch_size=DEFAULT_LEAD_AI_BATCH_SIZE,
    ):
        ai_batch_size = ai_batch_size or DEFAULT_LEAD_AI_BATCH_SIZE
        new_reels = [
            reel
            for reel in reels
            if not self.post_repository.exists_by_external_id(str(reel["id"]))
        ]

        text_filtered_reels = filter_reels_by_forbidden_terms(new_reels)

        eligible_reels = self.lead_ai_validator.filter_potential_leads(
            text_filtered_reels,
            batch_size=ai_batch_size,
        )
        self.last_failed_lead_ai_external_ids = (
            self.lead_ai_validator.last_failed_external_ids
        )

        return eligible_reels
