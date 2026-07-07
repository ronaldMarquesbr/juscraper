import logging
import os

from composition.wiring import build_instagram_service
from scrapping.apify.constants.defaults import DEFAULT_RESULTS_LIMIT


logger = logging.getLogger(__name__)


def run_process_reels_job():
    hashtags = _get_reels_hashtags()
    results_limit = _get_reels_results_limit()

    logger.info(
        "Starting process_reels job with hashtags=%s results_limit=%s",
        hashtags,
        results_limit,
    )

    service = build_instagram_service()
    saved_posts = service.process_reels(
        hashtags,
        results_limit=results_limit,
    )

    logger.info("Finished process_reels job. saved_posts=%s", len(saved_posts))

    return saved_posts


def _get_reels_hashtags():
    raw_hashtags = os.getenv("REELS_HASHTAGS")

    if not raw_hashtags:
        raise ValueError("REELS_HASHTAGS environment variable is not set")

    hashtags = [
        hashtag.strip()
        for hashtag in raw_hashtags.split(",")
        if hashtag.strip()
    ]

    if not hashtags:
        raise ValueError("REELS_HASHTAGS must include at least one hashtag")

    return hashtags


def _get_reels_results_limit():
    raw_results_limit = os.getenv("REELS_RESULTS_LIMIT")

    if not raw_results_limit:
        return DEFAULT_RESULTS_LIMIT

    try:
        results_limit = int(raw_results_limit)
    except ValueError as exc:
        raise ValueError("REELS_RESULTS_LIMIT must be an integer") from exc

    if results_limit <= 0:
        raise ValueError("REELS_RESULTS_LIMIT must be greater than zero")

    return results_limit
