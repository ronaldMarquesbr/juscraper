from services.posts.lead_validation import (
    contains_forbidden_term,
    filter_reels_by_forbidden_terms,
)


def test_forbidden_terms_filter_is_case_and_accent_insensitive():
    reels = [
        {"id": "1", "caption": "Conteudo sobre Previdencia"},
        {"id": "2", "caption": "APOSENTADORIA negada pelo INSS"},
        {"id": "3", "caption": "Dica trabalhista"},
    ]

    filtered_reels = filter_reels_by_forbidden_terms(
        reels,
        forbidden_terms=("aposentadoria",),
    )

    assert [reel["id"] for reel in filtered_reels] == ["1", "3"]
    assert contains_forbidden_term(
        "A\u00c7\u00c3O PREVIDENCI\u00c1RIA",
        ("previdenciaria",),
    )
