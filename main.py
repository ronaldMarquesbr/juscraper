import argparse
import logging

from dotenv import load_dotenv

from jobs.process_comments import run_process_comments_job
from jobs.process_reels import run_process_reels_job


RUN_NOW_JOBS = {
    "process_comments": run_process_comments_job,
    "process_reels": run_process_reels_job,
}


def main():
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )

    args = _parse_args()

    if args.run_now:
        RUN_NOW_JOBS[args.run_now]()
        return

    from jobs.scheduler import start_scheduler

    start_scheduler()


def _parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run-now",
        choices=RUN_NOW_JOBS.keys(),
        help="Run one job immediately instead of starting the scheduler",
    )

    return parser.parse_args()


if __name__ == "__main__":
    main()
