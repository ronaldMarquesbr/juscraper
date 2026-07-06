from utils.date_utils import parse_iso_timestamp_to_date
from models.enums.platform import Platform
from models.enums.post_status import PostStatus
from models.post import PostCreate
from repositories.post_repository import PostRepository
from services.posts.lead_validation import (
    filter_reels_by_forbidden_terms,
    passes_forbidden_terms_filter,
)


class ReelProcessor:
    def __init__(
        self,
        post_repository: PostRepository,
    ) -> None:
        self.post_repository = post_repository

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
    ):
        new_reels = [
            reel
            for reel in reels
            if not self.post_repository.exists_by_external_id(str(reel["id"]))
        ]

        return filter_reels_by_forbidden_terms(new_reels)

    def is_reel_eligible(self, reel):
        external_id = str(reel["id"])

        if self.post_repository.exists_by_external_id(external_id):
            return False

        return passes_forbidden_terms_filter(reel)
