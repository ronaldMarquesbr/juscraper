from supabase import Client

from db.supabase_client import SupabaseClient
from models.enums.post_status import PostStatus
from models.post import Post, PostCreate
from repositories.repository_util import model_to_insert_payload

POST_TABLE = "post"


class PostRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client: Client = client or SupabaseClient().client

    def exists_by_external_id(self, external_id: str) -> bool:
        query = (
            self.client.table(POST_TABLE)
            .select("id")
            .eq("external_id", external_id)
            .limit(1)
        )

        response = query.execute()

        return bool(response.data)

    def create(self, post: PostCreate) -> Post:
        payload = model_to_insert_payload(post)

        response = (
            self.client.table(POST_TABLE)
            .insert(payload)
            .select("*")
            .execute()
        )

        return Post.model_validate(response.data[0])

    def find_by_external_id(self, external_id: str) -> Post | None:
        query = (
            self.client.table(POST_TABLE)
            .select("*")
            .eq("external_id", external_id)
            .maybe_single()
        )

        response = query.execute()

        if not response.data:
            return None

        return Post.model_validate(response.data)

    def list_processable(self, limit=None):
        statuses = [
            status.value
            for status in PostStatus
            if PostStatus.is_processable(status)
        ]
        query = (
            self.client.table(POST_TABLE)
            .select("*")
            .in_("status", statuses)
            .order("created_at")
        )

        if limit:
            query = query.limit(limit)

        response = query.execute()

        return [Post.model_validate(post) for post in response.data]

    def update_status(self, post_id: int, status: PostStatus) -> Post:
        response = (
            self.client.table(POST_TABLE)
            .update({"status": status})
            .eq("id", post_id)
            .select("*")
            .execute()
        )

        return Post.model_validate(response.data[0])
