from typing import Any

from supabase import Client

from db.supabase_client import SupabaseClient


POST_TABLE = "post"


class PostRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client: Client = client or SupabaseClient().client

    def get_by_id(self, post_id: int) -> dict[str, Any] | None:
        response = (
            self.client.table(POST_TABLE)
            .select("*")
            .eq("id", post_id)
            .limit(1)
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]
