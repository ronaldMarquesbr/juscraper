from models.enums.comment_status import CommentStatus
from models.enums.lead_category import LeadCategory
from models.enums.lead_status import LeadStatus
from services.comments.comment_validator import CommentValidator
from services.posts.lead_ai_validator import CommentLeadAssessment


class FakeCommentRepository:
    def __init__(self, finalized_external_ids=None):
        self.finalized_external_ids = set(finalized_external_ids or [])
        self.checked_external_ids = []

    def exists_finalized_by_external_id(self, external_id):
        self.checked_external_ids.append(external_id)
        return external_id in self.finalized_external_ids


class FakeLeadAIValidator:
    def __init__(self, assessments):
        self.assessments = assessments
        self.received_comments = None
        self.received_batch_size = None

    def assess_comments(self, comments, batch_size):
        self.received_comments = comments
        self.received_batch_size = batch_size
        return self.assessments


def raw_comment(comment_id, text):
    return {
        "pk": comment_id,
        "text": text,
        "user": {"username": "usuario"},
    }


def test_classify_batch_uses_ai_for_meaningful_comments():
    ai_validator = FakeLeadAIValidator(
        {
            "1": CommentLeadAssessment(
                external_id="1",
                is_potential_lead=True,
                reason="relata problema trabalhista",
                category=LeadCategory.EMPLOYMENT.value,
                problem_description="Usuario relata demissao sem receber verbas.",
            )
        }
    )
    validator = CommentValidator(FakeCommentRepository(), ai_validator)

    results = validator.classify_batch(
        [raw_comment("1", "fui demitido sem receber")],
        batch_size=5,
    )

    assert results[0].status == CommentStatus.CLASSIFIED
    assert results[0].is_lead is True
    assert results[0].reason == "relata problema trabalhista"
    assert results[0].lead == {
        "name": None,
        "username": "usuario",
        "problem_description": "Usuario relata demissao sem receber verbas.",
        "category": LeadCategory.EMPLOYMENT,
        "status": LeadStatus.NEW,
    }
    assert "comment_id" not in results[0].lead
    assert ai_validator.received_batch_size == 5


def test_classify_batch_sends_short_relevant_comment_to_ai():
    ai_validator = FakeLeadAIValidator(
        {
            "1": CommentLeadAssessment(
                external_id="1",
                is_potential_lead=True,
                category=LeadCategory.EMPLOYMENT.value,
                problem_description="Usuario relata demissao.",
            )
        }
    )
    validator = CommentValidator(FakeCommentRepository(), ai_validator)

    results = validator.classify_batch([raw_comment("1", "Fui demitido")])

    assert results[0].status == CommentStatus.CLASSIFIED
    assert ai_validator.received_comments == [raw_comment("1", "Fui demitido")]


def test_classify_batch_ignores_empty_emoji_and_mentions_without_ai_call():
    ai_validator = FakeLeadAIValidator({})
    validator = CommentValidator(FakeCommentRepository(), ai_validator)

    results = validator.classify_batch(
        [
            raw_comment("1", "@amigo"),
            raw_comment("2", "\U0001f60d\U0001f60d\U0001f60d"),
        ]
    )

    assert [result.status for result in results] == [
        CommentStatus.IGNORED,
        CommentStatus.IGNORED,
    ]
    assert ai_validator.received_comments == []


def test_classify_batch_treats_missing_ai_assessment_as_pending_ai():
    ai_validator = FakeLeadAIValidator({})
    validator = CommentValidator(FakeCommentRepository(), ai_validator)

    results = validator.classify_batch(
        [raw_comment("1", "meu produto veio quebrado")]
    )

    assert results[0].status == CommentStatus.PENDING_AI
    assert results[0].is_lead is False
    assert results[0].reason == "Unable to classify comment with AI providers"


def test_classify_batch_ignores_genuine_negative_ai_assessment():
    ai_validator = FakeLeadAIValidator(
        {
            "1": CommentLeadAssessment(
                external_id="1",
                is_potential_lead=False,
                reason="elogio generico",
            )
        }
    )
    validator = CommentValidator(FakeCommentRepository(), ai_validator)

    results = validator.classify_batch([raw_comment("1", "video muito bom")])

    assert results[0].status == CommentStatus.IGNORED
    assert results[0].is_lead is False
    assert results[0].reason == "elogio generico"


def test_classify_batch_warns_and_keeps_classification_when_lead_category_invalid(
    caplog,
):
    ai_validator = FakeLeadAIValidator(
        {
            "1": CommentLeadAssessment(
                external_id="1",
                is_potential_lead=True,
                reason="relata problema",
                category="CRIMINAL",
                problem_description="Usuario relata problema juridico.",
            )
        }
    )
    validator = CommentValidator(FakeCommentRepository(), ai_validator)

    with caplog.at_level("WARNING"):
        results = validator.classify_batch(
            [raw_comment("1", "preciso de ajuda com processo")]
        )

    assert results[0].status == CommentStatus.CLASSIFIED
    assert results[0].is_lead is True
    assert results[0].lead is None
    assert "invalid/missing category" in caplog.text


def test_is_already_processed_only_checks_finalized_comments():
    repository = FakeCommentRepository(finalized_external_ids={"1"})
    validator = CommentValidator(repository, FakeLeadAIValidator({}))

    assert validator.is_already_processed(raw_comment("1", "ja finalizado"))
    assert not validator.is_already_processed(raw_comment("2", "pendente ia"))
    assert repository.checked_external_ids == ["1", "2"]
