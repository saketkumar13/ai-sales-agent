from apscheduler.schedulers.background import BackgroundScheduler
from db.session import SessionLocal
from reporting.report_generator import generate_daily_report
from scheduler.followups import run_followup_scheduler

_scheduler: BackgroundScheduler | None = None


def _followup_job():
    with SessionLocal() as db:
        run_followup_scheduler(db)


def run_daily_report_job():
    with SessionLocal() as db:
        return generate_daily_report(db)


def start_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(_followup_job, "interval", minutes=30, id="followup_scheduler_job", replace_existing=True)
    _scheduler.add_job(run_daily_report_job, "cron", hour=18, minute=0, id="daily_report_job", replace_existing=True)
    _scheduler.start()
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
