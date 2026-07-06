from services.posts.reel_processor import ReelProcessor


class FakePostRepository:
    def __init__(self, existing_external_ids=None):
        self.existing_external_ids = set(existing_external_ids or [])

    def exists_by_external_id(self, external_id):
        return external_id in self.existing_external_ids


def test_get_eligible_reels_only_filters_duplicates_and_forbidden_terms(monkeypatch):
    monkeypatch.setattr(
        "services.posts.lead_validation.FORBIDDEN_TERMS",
        ("proibido",),
    )
    processor = ReelProcessor(FakePostRepository(existing_external_ids={"1"}))
    reels = [
        {"id": "1", "caption": "conteudo trabalhista"},
        {"id": "2", "caption": "conteudo proibido"},
        {"id": "3", "caption": "conteudo previdenciario"},
    ]

    eligible_reels = processor.get_eligible_reels(reels)

    assert [reel["id"] for reel in eligible_reels] == ["3"]
