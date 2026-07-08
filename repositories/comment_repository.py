from typing import Any

from supabase import Client

from db.supabase_client import SupabaseClient


COMMENT_TABLE = "comment"


class CommentRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client: Client = client or SupabaseClient().client

    def get_by_id(self, comment_id: int) -> dict[str, Any] | None:
        response = (
            self.client.table(COMMENT_TABLE)
            .select("*")
            .eq("id", comment_id)
            .limit(1)
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]
