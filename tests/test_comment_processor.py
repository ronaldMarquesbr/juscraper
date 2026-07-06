from models.enums.lead_category import LeadCategory
from models.enums.lead_status import LeadStatus
from services.comments.comment_processor import CommentProcessor


class FakeLeadRepository:
    def __init__(self):
        self.created_lead = None

    def create(self, lead):
        self.created_lead = lead
        return lead


class FakeValidation:
    is_lead = True
    lead = {
        "name": None,
        "username": "usuario",
        "problem_description": "Usuario relata demissao sem receber verbas.",
        "category": LeadCategory.EMPLOYMENT,
        "status": LeadStatus.NEW,
    }


def test_save_lead_persists_lead_payload_with_comment_id():
    lead_repository = FakeLeadRepository()
    processor = CommentProcessor(
        post_repository=None,
        comment_repository=None,
        comment_validator=None,
        comment_classification_repository=None,
        lead_repository=lead_repository,
    )

    created_lead = processor.save_lead(comment_id=10, validation=FakeValidation())

    assert created_lead.comment_id == 10
    assert created_lead.username == "usuario"
    assert created_lead.problem_description == (
        "Usuario relata demissao sem receber verbas."
    )
    assert created_lead.category == LeadCategory.EMPLOYMENT
    assert created_lead.status == LeadStatus.NEW
