import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from jobs.process_comments import run_process_comments_job
from jobs.process_reels import run_process_reels_job


logger = logging.getLogger(__name__)
PROCESS_COMMENTS_JOB_ID = "process_comments"
PROCESS_REELS_JOB_ID = "process_reels"


def register_jobs(scheduler):
    scheduler.add_job(
        run_process_reels_job,
        trigger=IntervalTrigger(hours=2),
        id=PROCESS_REELS_JOB_ID,
        name="Process Instagram reels",
        replace_existing=True,
    )
    scheduler.add_job(
        run_process_comments_job,
        trigger=IntervalTrigger(hours=2),
        id=PROCESS_COMMENTS_JOB_ID,
        name="Process Instagram comments",
        replace_existing=True,
    )


def start_scheduler():
    scheduler = BlockingScheduler()
    register_jobs(scheduler)

    logger.info(
        "Starting scheduler with process_reels and process_comments intervals of 2 hours"
    )
    scheduler.start()
