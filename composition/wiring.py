from db.supabase_client import SupabaseClient
from repositories.comment_classification_repository import CommentClassificationRepository
from repositories.comment_repository import CommentRepository
from repositories.lead_repository import LeadRepository
from repositories.post_repository import PostRepository
from scrapping.apify.apify_instagram_search import ApifyInstagramSearch
from scrapping.apify.apify_service import ApifyService
from scrapping.http.http_client import HttpClient
from scrapping.instagram.instagram_client import InstagramClient
from scrapping.instagram.instagram_config import InstagramConfig
from scrapping.instagram.instagram_query_builder import InstagramQueryBuilder
from scrapping.instagram.instagram_scrapper import InstagramScrapper
from scrapping.instagram.instagram_session_factory import InstagramSessionFactory
from services.comments.comment_processor import CommentProcessor
from services.comments.comment_validator import CommentValidator
from services.instagram_service import InstagramService
from services.posts.reel_processor import ReelProcessor


def build_instagram_service():
    supabase_client = SupabaseClient().client

    post_repository = PostRepository(supabase_client)
    comment_repository = CommentRepository(supabase_client)
    comment_classification_repository = CommentClassificationRepository(supabase_client)
    lead_repository = LeadRepository(supabase_client)

    apify_search = ApifyInstagramSearch(ApifyService())
    reel_processor = ReelProcessor(post_repository)
    instagram_scrapper = _build_instagram_scrapper()
    comment_validator = CommentValidator(comment_repository)
    comment_processor = CommentProcessor(
        post_repository,
        comment_repository,
        comment_validator,
        comment_classification_repository,
        lead_repository,
    )

    return InstagramService(
        apify_search,
        post_repository,
        reel_processor,
        instagram_scrapper,
        comment_validator,
        comment_processor,
    )


def _build_instagram_scrapper():
    config = InstagramConfig.from_env()
    session = InstagramSessionFactory(config).create()
    http_client = HttpClient(session)
    instagram_client = InstagramClient(http_client, InstagramQueryBuilder())

    return InstagramScrapper(instagram_client)
