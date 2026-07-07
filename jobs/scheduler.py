import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from jobs.process_reels import run_process_reels_job


logger = logging.getLogger(__name__)
PROCESS_REELS_JOB_ID = "process_reels"


def register_jobs(scheduler):
    scheduler.add_job(
        run_process_reels_job,
        trigger=IntervalTrigger(hours=2),
        id=PROCESS_REELS_JOB_ID,
        name="Process Instagram reels",
        replace_existing=True,
    )


def start_scheduler():
    scheduler = BlockingScheduler()
    register_jobs(scheduler)

    logger.info("Starting scheduler with process_reels interval of 2 hours")
    scheduler.start()
