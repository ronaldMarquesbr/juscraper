from supabase import Client

from db.supabase_client import SupabaseClient
from models.lawyer import Lawyer, LawyerCreate
from repositories.repository_util import model_to_insert_payload


LAWYER_TABLE = "lawyer"


class LawyerRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client: Client = client or SupabaseClient().client

    def list_all(self) -> list[Lawyer]:
        response = (
            self.client.table(LAWYER_TABLE)
            .select("*")
            .order("created_at", desc=True)
            .execute()
        )

        return [Lawyer.model_validate(item) for item in response.data or []]

    def list_active(self) -> list[Lawyer]:
        response = (
            self.client.table(LAWYER_TABLE)
            .select("*")
            .eq("active", True)
            .order("created_at", desc=True)
            .execute()
        )

        return [Lawyer.model_validate(item) for item in response.data or []]

    def get_by_id(self, lawyer_id: int) -> Lawyer | None:
        response = (
            self.client.table(LAWYER_TABLE)
            .select("*")
            .eq("id", lawyer_id)
            .limit(1)
            .execute()
        )

        if not response.data:
            return None

        return Lawyer.model_validate(response.data[0])

    def create(self, lawyer: LawyerCreate) -> Lawyer:
        payload = model_to_insert_payload(lawyer)

        response = (
            self.client.table(LAWYER_TABLE)
            .insert(payload)
            .select("*")
            .execute()
        )

        return Lawyer.model_validate(response.data[0])

    def update(self, lawyer_id: int, lawyer: LawyerCreate) -> Lawyer:
        payload = model_to_insert_payload(lawyer)

        response = (
            self.client.table(LAWYER_TABLE)
            .update(payload)
            .eq("id", lawyer_id)
            .select("*")
            .execute()
        )

        return Lawyer.model_validate(response.data[0])

    def set_active(self, lawyer_id: int, active: bool) -> Lawyer:
        response = (
            self.client.table(LAWYER_TABLE)
            .update({"active": active})
            .eq("id", lawyer_id)
            .select("*")
            .execute()
        )

        return Lawyer.model_validate(response.data[0])

    def delete(self, lawyer_id: int) -> None:
        (
            self.client.table(LAWYER_TABLE)
            .delete()
            .eq("id", lawyer_id)
            .execute()
        )
