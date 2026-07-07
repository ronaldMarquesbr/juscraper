import os


class InstagramConfig:
    def __init__(self, session_id, csrf_token):
        self.session_id = session_id
        self.csrf_token = csrf_token

    @classmethod
    def from_env(cls):
        session_id = os.getenv("INSTAGRAM_SESSION_ID")
        csrf_token = os.getenv("INSTAGRAM_CSRF_TOKEN")

        if not session_id:
            raise ValueError("INSTAGRAM_SESSION_ID environment variable is not set")
        if not csrf_token:
            raise ValueError("INSTAGRAM_CSRF_TOKEN environment variable is not set")

        return cls(session_id, csrf_token)
