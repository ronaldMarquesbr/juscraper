from typing import Any

import bcrypt
from supabase import Client

from db.supabase_client import SupabaseClient


USER_TABLE = "app_user"


class UserRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client: Client = client or SupabaseClient().client

    def list_all(self) -> list[dict[str, Any]]:
        response = (
            self.client.table(USER_TABLE)
            .select("id, created_at, name, email, role, active, lawyer_id")
            .order("created_at", desc=True)
            .execute()
        )

        return response.data or []

    def get_by_id(self, user_id: int) -> dict[str, Any] | None:
        response = (
            self.client.table(USER_TABLE)
            .select("id, created_at, name, email, role, active, lawyer_id")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]

    def get_by_email(self, email: str) -> dict[str, Any] | None:
        response = (
            self.client.table(USER_TABLE)
            .select("*")
            .eq("email", email.lower().strip())
            .limit(1)
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]

    def create_user(
        self,
        name: str,
        email: str,
        password: str,
        role: str = "ADMIN",
        lawyer_id: int | None = None,
        active: bool = True,
    ) -> dict[str, Any]:
        password_hash = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt(),
        ).decode("utf-8")

        payload = {
            "name": name.strip(),
            "email": email.lower().strip(),
            "password_hash": password_hash,
            "role": role,
            "lawyer_id": lawyer_id,
            "active": active,
        }

        response = (
            self.client.table(USER_TABLE)
            .insert(payload)
            .select("id, created_at, name, email, role, active, lawyer_id")
            .execute()
        )

        return response.data[0]

    def set_active(self, user_id: int, active: bool) -> dict[str, Any] | None:
        response = (
            self.client.table(USER_TABLE)
            .update({"active": active})
            .eq("id", user_id)
            .select("id, created_at, name, email, role, active, lawyer_id")
            .execute()
        )

        if not response.data:
            return None

        return response.data[0]

    def verify_password(self, password: str, password_hash: str) -> bool:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
