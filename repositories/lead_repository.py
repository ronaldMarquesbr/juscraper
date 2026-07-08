from typing import Any

from supabase import Client

from db.supabase_client import SupabaseClient
from models.lead import Lead, LeadCreate
from repositories.repository_util import model_to_insert_payload


LEAD_TABLE = "lead"


class LeadRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client: Client = client or SupabaseClient().client

    def create(self, lead: LeadCreate) -> Lead:
        payload = model_to_insert_payload(lead)

        response = (
            self.client.table(LEAD_TABLE)
            .insert(payload)
            .select("*")
            .execute()
        )

        return Lead.model_validate(response.data[0])

    def list_all(
        self,
        status: str | None = None,
        category: str | None = None,
        limit: int = 100,
        include_discarded: bool = False,
    ) -> list[dict[str, Any]]:
        query = (
            self.client.table(LEAD_TABLE)
            .select("*")
            .order("created_at", desc=True)
            .limit(limit)
        )

        if status:
            query = query.eq("status", status)
        elif not include_discarded:
            query = query.neq("status", "DISCARDED")

        if category:
            query = query.eq("category", category)

        response = query.execute()

        return response.data or []

    def list_by_ids(
        self,
        lead_ids: list[int],
        status: str | None = None,
        category: str | None = None,
        include_discarded: bool = False,
    ) -> list[dict[str, Any]]:
        if not lead_ids:
            return []

        query = (
            self.client.table(LEAD_TABLE)
            .select("*")
            .in_("id", lead_ids)
            .order("created_at", desc=True)
        )

        if status:
            query = query.eq("status", status)
        elif not include_discarded:
            query = query.neq("status", "DISCARDED")

        if category:
            query = query.eq("category", category)

        response = query.execute()

        return response.data or []

    def get_by_id(self, lead_id: int) -> dict[str, Any] | None:
        response = (
            self.client.table(LEAD_TABLE)
            .select("*")
            .eq("id", lead_id)
            .limit(1)
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]

    def update_status(self, lead_id: int, status: str) -> dict[str, Any] | None:
        response = (
            self.client.table(LEAD_TABLE)
            .update({"status": status})
            .eq("id", lead_id)
            .select("*")
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]
