from typing import Any

from supabase import Client

from db.supabase_client import SupabaseClient


LEAD_LAWYER_TABLE = "lead_lawyer"


class LeadLawyerRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client: Client = client or SupabaseClient().client

    def list_all(self) -> list[dict[str, Any]]:
        response = (
            self.client.table(LEAD_LAWYER_TABLE)
            .select("*")
            .order("created_at", desc=True)
            .execute()
        )

        return response.data or []

    def list_by_lead(self, lead_id: int) -> list[dict[str, Any]]:
        response = (
            self.client.table(LEAD_LAWYER_TABLE)
            .select("*")
            .eq("lead_id", lead_id)
            .order("created_at", desc=True)
            .execute()
        )

        return response.data or []

    def list_by_lawyer(self, lawyer_id: int) -> list[dict[str, Any]]:
        response = (
            self.client.table(LEAD_LAWYER_TABLE)
            .select("*")
            .eq("lawyer_id", lawyer_id)
            .order("created_at", desc=True)
            .execute()
        )

        return response.data or []

    def get_lead_ids_by_lawyer(self, lawyer_id: int) -> list[int]:
        assignments = self.list_by_lawyer(lawyer_id)
        return [assignment["lead_id"] for assignment in assignments if assignment.get("lead_id")]

    def exists(self, lead_id: int, lawyer_id: int) -> bool:
        response = (
            self.client.table(LEAD_LAWYER_TABLE)
            .select("id")
            .eq("lead_id", lead_id)
            .eq("lawyer_id", lawyer_id)
            .limit(1)
            .execute()
        )

        return bool(response.data)

    def assign(
        self,
        lead_id: int,
        lawyer_id: int,
        status: str = "ASSIGNED",
    ) -> dict[str, Any] | None:
        existing = (
            self.client.table(LEAD_LAWYER_TABLE)
            .select("*")
            .eq("lead_id", lead_id)
            .eq("lawyer_id", lawyer_id)
            .limit(1)
            .execute()
        )

        if existing.data:
            return existing.data[0]

        response = (
            self.client.table(LEAD_LAWYER_TABLE)
            .insert(
                {
                    "lead_id": lead_id,
                    "lawyer_id": lawyer_id,
                    "status": status,
                }
            )
            .select("*")
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]

    def update_status(
        self,
        assignment_id: int,
        status: str,
    ) -> dict[str, Any] | None:
        response = (
            self.client.table(LEAD_LAWYER_TABLE)
            .update({"status": status})
            .eq("id", assignment_id)
            .select("*")
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]
