import logging
import os

from composition.wiring import build_instagram_service


logger = logging.getLogger(__name__)
DEFAULT_COMMENTS_POSTS_LIMIT = 1000


def run_process_comments_job():
    posts_limit = _get_comments_posts_limit()

    logger.info("Starting process_comments job with posts_limit=%s", posts_limit)

    service = build_instagram_service()
    results = service.process_pending_comments(limit=posts_limit)

    saved_comments = sum(result["comments"] for result in results)
    failures = sum(1 for result in results if result["error"])

    logger.info(
        "Finished process_comments job. processed_posts=%s saved_comments=%s failures=%s",
        len(results),
        saved_comments,
        failures,
    )

    return results


def _get_comments_posts_limit():
    raw_posts_limit = os.getenv("COMMENTS_POSTS_LIMIT")

    if not raw_posts_limit:
        return DEFAULT_COMMENTS_POSTS_LIMIT

    try:
        posts_limit = int(raw_posts_limit)
    except ValueError as exc:
        raise ValueError("COMMENTS_POSTS_LIMIT must be an integer") from exc

    if posts_limit <= 0:
        raise ValueError("COMMENTS_POSTS_LIMIT must be greater than zero")

    return posts_limit
