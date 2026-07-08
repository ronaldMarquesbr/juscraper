import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from models.lawyer import LawyerCreate
from repositories.lawyer_repository import LawyerRepository
from repositories.lead_lawyer_repository import LeadLawyerRepository
from repositories.lead_repository import LeadRepository
from repositories.comment_repository import CommentRepository
from repositories.post_repository import PostRepository
from repositories.user_repository import UserRepository


load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Juscraper Web")

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)

templates = Jinja2Templates(directory=BASE_DIR / "templates")

PUBLIC_PATHS = {
    "/login",
    "/favicon.ico",
}

ADMIN_ONLY_PREFIXES = (
    "/users",
    "/lawyers",
)

LEAD_STATUSES = [
    "NEW",
    "PENDING_AI",
    "SENT",
]

LEAD_CATEGORIES = [
    "EMPLOYMENT",
    "CONSUMER",
    "FAMILY",
    "SOCIAL_SECURITY",
    "CIVIL",
]

LEAD_LAWYER_STATUSES = [
    "ASSIGNED",
    "NOTIFIED",
    "ACCEPTED",
    "REJECTED",
    "CONTACTED",
    "CLOSED",
]


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path

    if path.startswith("/static") or path in PUBLIC_PATHS:
        return await call_next(request)

    if not request.session.get("authenticated"):
        return RedirectResponse(url="/login", status_code=303)

    if path.startswith(ADMIN_ONLY_PREFIXES) and normalize_role(request.session.get("user_role")) != "ADMIN":
        return RedirectResponse(url="/dashboard", status_code=303)

    return await call_next(request)


# IMPORTANTE:
# Este middleware precisa ficar DEPOIS do @app.middleware acima.
# Assim, a sessão é criada antes do auth_middleware acessar request.session.
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("WEB_SESSION_SECRET", "juscraper-secret-local"),
    same_site="lax",
    https_only=False,
)


def get_lawyer_repository() -> LawyerRepository:
    return LawyerRepository()


def get_lead_repository() -> LeadRepository:
    return LeadRepository()


def get_comment_repository() -> CommentRepository:
    return CommentRepository()


def get_post_repository() -> PostRepository:
    return PostRepository()


def get_lead_lawyer_repository() -> LeadLawyerRepository:
    return LeadLawyerRepository()


def get_user_repository() -> UserRepository:
    return UserRepository()


def normalize_role(role: str | None) -> str:
    return str(role or "").strip().upper()


def current_user(request: Request) -> dict:
    return {
        "id": request.session.get("user_id"),
        "name": request.session.get("user_name"),
        "email": request.session.get("user_email"),
        "role": normalize_role(request.session.get("user_role")),
        "lawyer_id": request.session.get("lawyer_id"),
    }


def item_value(item, key: str):
    if isinstance(item, dict):
        return item.get(key)

    return getattr(item, key, None)


def is_admin(request: Request) -> bool:
    return normalize_role(request.session.get("user_role")) == "ADMIN"


def user_can_access_lead(request: Request, lead_id: int) -> bool:
    role = normalize_role(request.session.get("user_role"))

    if role == "ADMIN":
        return True

    if role != "LAWYER":
        return False

    lawyer_id = request.session.get("lawyer_id")

    if not lawyer_id:
        return False

    return get_lead_lawyer_repository().exists(
        lead_id=lead_id,
        lawyer_id=int(lawyer_id),
    )


def get_visible_leads_for_user(
    request: Request,
    status: str | None = None,
    category: str | None = None,
):
    user = current_user(request)

    if normalize_role(user.get("role")) == "LAWYER" and user.get("lawyer_id"):
        lead_ids = get_lead_lawyer_repository().get_lead_ids_by_lawyer(
            lawyer_id=int(user["lawyer_id"]),
        )

        if not lead_ids:
            return []

        return get_lead_repository().list_by_ids(
            lead_ids=lead_ids,
            status=status,
            category=category,
            include_discarded=False,
        )

    return get_lead_repository().list_all(
        status=status,
        category=category,
        include_discarded=False,
    )


@app.get("/")
def home():
    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/login")
def login_form(request: Request):
    if request.session.get("authenticated"):
        return RedirectResponse(url="/dashboard", status_code=303)

    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "title": "Login | Juscraper",
            "error": None,
        },
    )


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    user_repo = get_user_repository()
    user = user_repo.get_by_email(username)

    if not user:
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "title": "Login | Juscraper",
                "error": "Usuário ou senha inválidos.",
            },
            status_code=401,
        )

    if not user.get("active"):
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "title": "Login | Juscraper",
                "error": "Usuário inativo.",
            },
            status_code=403,
        )

    password_is_valid = user_repo.verify_password(
        password=password,
        password_hash=user["password_hash"],
    )

    if not password_is_valid:
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "title": "Login | Juscraper",
                "error": "Usuário ou senha inválidos.",
            },
            status_code=401,
        )

    request.session["authenticated"] = True
    request.session["user_id"] = user["id"]
    request.session["user_name"] = user["name"]
    request.session["user_email"] = user["email"]
    request.session["user_role"] = normalize_role(user.get("role"))
    request.session["lawyer_id"] = user.get("lawyer_id")

    return RedirectResponse(url="/dashboard", status_code=303)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@app.get("/dashboard")
def dashboard(request: Request):
    leads = get_visible_leads_for_user(request)
    all_leads_for_metrics = leads

    if is_admin(request):
        all_leads_for_metrics = get_lead_repository().list_all(
            limit=500,
            include_discarded=True,
        )

    lawyers = get_lawyer_repository().list_all()
    users = get_user_repository().list_all() if is_admin(request) else []

    total_leads = len(all_leads_for_metrics)
    new_leads = len([lead for lead in all_leads_for_metrics if lead.get("status") == "NEW"])
    pending_ai_leads = len([lead for lead in all_leads_for_metrics if lead.get("status") == "PENDING_AI"])
    sent_leads = len([lead for lead in all_leads_for_metrics if lead.get("status") == "SENT"])
    discarded_leads = len([lead for lead in all_leads_for_metrics if lead.get("status") == "DISCARDED"])
    active_lawyers = len([lawyer for lawyer in lawyers if item_value(lawyer, "active")])

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "title": "Dashboard | Juscraper",
            "page_title": "Dashboard",
            "page_subtitle": "Resumo geral do fluxo de leads jurídicos.",
            "current_user": current_user(request),
            "total_leads": total_leads,
            "new_leads": new_leads,
            "pending_ai_leads": pending_ai_leads,
            "sent_leads": sent_leads,
            "discarded_leads": discarded_leads,
            "active_lawyers": active_lawyers,
            "total_users": len(users),
            "recent_leads": leads[:5],
        },
    )


@app.get("/leads")
def list_leads(
    request: Request,
    status: str | None = None,
    category: str | None = None,
):
    leads = get_visible_leads_for_user(
        request,
        status=status or None,
        category=category or None,
    )

    return templates.TemplateResponse(
        request,
        "leads/index.html",
        {
            "leads": leads,
            "selected_status": status or "",
            "selected_category": category or "",
            "statuses": LEAD_STATUSES,
            "categories": LEAD_CATEGORIES,
            "title": "Leads | Juscraper",
            "page_title": "Leads",
            "page_subtitle": "Visualize, revise e acompanhe os leads capturados.",
            "current_user": current_user(request),
        },
    )


@app.get("/leads/{lead_id}")
def lead_detail(request: Request, lead_id: int):
    if not user_can_access_lead(request, lead_id):
        return RedirectResponse(url="/dashboard", status_code=303)

    lead = get_lead_repository().get_by_id(lead_id)

    if not lead:
        return RedirectResponse(url="/leads", status_code=303)

    origin_comment = None
    origin_post = None

    if lead.get("comment_id"):
        origin_comment = get_comment_repository().get_by_id(
            int(lead["comment_id"]),
        )

        if origin_comment and origin_comment.get("post_id"):
            origin_post = get_post_repository().get_by_id(
                int(origin_comment["post_id"]),
            )

    lawyers = get_lawyer_repository().list_all()
    active_lawyers = [lawyer for lawyer in lawyers if item_value(lawyer, "active")]
    assignments = get_lead_lawyer_repository().list_by_lead(lead_id)
    assignments_with_lawyers = []

    for assignment in assignments:
        lawyer = get_lawyer_repository().get_by_id(assignment["lawyer_id"])
        assignments_with_lawyers.append(
            {
                "assignment": assignment,
                "lawyer": lawyer,
            }
        )

    matched_lawyers = [
        lawyer
        for lawyer in active_lawyers
        if item_value(lawyer, "specialty") == lead.get("category")
    ]

    return templates.TemplateResponse(
        request,
        "leads/detail.html",
        {
            "lead": lead,
            "origin_comment": origin_comment,
            "origin_post": origin_post,
            "active_lawyers": active_lawyers,
            "matched_lawyers": matched_lawyers,
            "assignments_with_lawyers": assignments_with_lawyers,
            "lead_lawyer_statuses": LEAD_LAWYER_STATUSES,
            "title": f"Lead #{lead_id} | Juscraper",
            "page_title": f"Lead #{lead_id}",
            "page_subtitle": "Detalhes, origem e atribuição do lead.",
            "current_user": current_user(request),
        },
    )


@app.post("/leads/{lead_id}/status")
def update_lead_status(
    lead_id: int,
    status: str = Form(...),
):
    get_lead_repository().update_status(lead_id, status)
    return RedirectResponse(url="/leads", status_code=303)


@app.post("/leads/{lead_id}/assign")
def assign_lead_to_lawyer(
    lead_id: int,
    lawyer_id: int = Form(...),
):
    get_lead_lawyer_repository().assign(
        lead_id=lead_id,
        lawyer_id=lawyer_id,
        status="ASSIGNED",
    )

    return RedirectResponse(url=f"/leads/{lead_id}", status_code=303)


@app.post("/lead-lawyer/{assignment_id}/status")
def update_lead_lawyer_status(
    assignment_id: int,
    lead_id: int = Form(...),
    status: str = Form(...),
):
    get_lead_lawyer_repository().update_status(
        assignment_id=assignment_id,
        status=status,
    )

    return RedirectResponse(url=f"/leads/{lead_id}", status_code=303)


@app.get("/lawyers")
def list_lawyers(request: Request):
    lawyers = get_lawyer_repository().list_all()

    return templates.TemplateResponse(
        request,
        "lawyers/index.html",
        {
            "lawyers": lawyers,
            "title": "Advogados | Juscraper",
            "page_title": "Advogados",
            "page_subtitle": "Cadastre e gerencie os advogados do projeto.",
            "current_user": current_user(request),
        },
    )


@app.get("/lawyers/new")
def new_lawyer_form(request: Request):
    return templates.TemplateResponse(
        request,
        "lawyers/form.html",
        {
            "lawyer": None,
            "action": "/lawyers",
            "page_title": "Novo advogado",
            "page_subtitle": "Preencha os dados profissionais do advogado.",
            "title": "Novo advogado | Juscraper",
            "current_user": current_user(request),
        },
    )


@app.post("/lawyers")
def create_lawyer(
    name: str = Form(...),
    email: str = Form(...),
    phone_number: str = Form(...),
    specialty: str = Form(""),
    active: str | None = Form(None),
):
    lawyer = LawyerCreate(
        name=name.strip(),
        email=email.strip(),
        phone_number=phone_number.strip(),
        specialty=specialty.strip() or None,
        active=active == "on",
    )

    get_lawyer_repository().create(lawyer)
    return RedirectResponse(url="/lawyers", status_code=303)


@app.get("/lawyers/{lawyer_id}/edit")
def edit_lawyer_form(request: Request, lawyer_id: int):
    lawyer = get_lawyer_repository().get_by_id(lawyer_id)

    if lawyer is None:
        return RedirectResponse(url="/lawyers", status_code=303)

    return templates.TemplateResponse(
        request,
        "lawyers/form.html",
        {
            "lawyer": lawyer,
            "action": f"/lawyers/{lawyer_id}",
            "page_title": "Editar advogado",
            "page_subtitle": "Atualize os dados profissionais do advogado.",
            "title": "Editar advogado | Juscraper",
            "current_user": current_user(request),
        },
    )


@app.post("/lawyers/{lawyer_id}")
def update_lawyer(
    lawyer_id: int,
    name: str = Form(...),
    email: str = Form(...),
    phone_number: str = Form(...),
    specialty: str = Form(""),
    active: str | None = Form(None),
):
    lawyer = LawyerCreate(
        name=name.strip(),
        email=email.strip(),
        phone_number=phone_number.strip(),
        specialty=specialty.strip() or None,
        active=active == "on",
    )

    get_lawyer_repository().update(lawyer_id, lawyer)
    return RedirectResponse(url="/lawyers", status_code=303)


@app.post("/lawyers/{lawyer_id}/activate")
def activate_lawyer(lawyer_id: int):
    get_lawyer_repository().set_active(lawyer_id, True)
    return RedirectResponse(url="/lawyers", status_code=303)


@app.post("/lawyers/{lawyer_id}/deactivate")
def deactivate_lawyer(lawyer_id: int):
    get_lawyer_repository().set_active(lawyer_id, False)
    return RedirectResponse(url="/lawyers", status_code=303)


@app.post("/lawyers/{lawyer_id}/delete")
def delete_lawyer(lawyer_id: int):
    get_lawyer_repository().delete(lawyer_id)
    return RedirectResponse(url="/lawyers", status_code=303)


@app.get("/users")
def list_users(request: Request):
    users = get_user_repository().list_all()
    lawyers = get_lawyer_repository().list_all()

    lawyers_by_id = {
        item_value(lawyer, "id"): item_value(lawyer, "name")
        for lawyer in lawyers
    }

    return templates.TemplateResponse(
        request,
        "users/index.html",
        {
            "users": users,
            "lawyers": lawyers,
            "lawyers_by_id": lawyers_by_id,
            "title": "Usuários | Juscraper",
            "page_title": "Usuários",
            "page_subtitle": "Gerencie os acessos ao painel.",
            "current_user": current_user(request),
            "error": None,
        },
    )


@app.post("/users")
def create_user(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form("ADMIN"),
    lawyer_id: str = Form(""),
    active: str | None = Form(None),
):
    user_repo = get_user_repository()
    existing_user = user_repo.get_by_email(email)

    if existing_user:
        users = user_repo.list_all()
        lawyers = get_lawyer_repository().list_all()
        lawyers_by_id = {
            item_value(lawyer, "id"): item_value(lawyer, "name")
            for lawyer in lawyers
        }

        return templates.TemplateResponse(
            request,
            "users/index.html",
            {
                "users": users,
                "lawyers": lawyers,
                "lawyers_by_id": lawyers_by_id,
                "title": "Usuários | Juscraper",
                "page_title": "Usuários",
                "page_subtitle": "Gerencie os acessos ao painel.",
                "current_user": current_user(request),
                "error": "Já existe um usuário com esse e-mail.",
            },
            status_code=400,
        )

    selected_lawyer_id = int(lawyer_id) if lawyer_id and role == "LAWYER" else None

    user_repo.create_user(
        name=name,
        email=email,
        password=password,
        role=role,
        lawyer_id=selected_lawyer_id,
        active=active == "on",
    )

    return RedirectResponse(url="/users", status_code=303)


@app.post("/users/{user_id}/activate")
def activate_user(user_id: int):
    get_user_repository().set_active(user_id, True)
    return RedirectResponse(url="/users", status_code=303)


@app.post("/users/{user_id}/deactivate")
def deactivate_user(user_id: int):
    get_user_repository().set_active(user_id, False)
    return RedirectResponse(url="/users", status_code=303)


@app.get("/automations")
def automations(request: Request):
    return templates.TemplateResponse(
        request,
        "automations.html",
        {
            "title": "Automações | Juscraper",
            "page_title": "Automações",
            "page_subtitle": "Integrações do Supabase, n8n Cloud e WhatsApp.",
            "current_user": current_user(request),
        },
    )
