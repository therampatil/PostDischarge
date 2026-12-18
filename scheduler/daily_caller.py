import asyncio
import logging
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from agents.call_agent import RetellCallAgent
from db.queries import (
    get_doctor,
    get_patient,
    get_patient_call_history,
    get_patients_with_daily_calls_enabled,
    get_patients_due_for_call_today,
    get_todays_calls,
)


logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


def _compute_recovery_day(discharge_date: date) -> int:
    delta_days = (date.today() - discharge_date).days + 1
    return 1 if delta_days < 1 else delta_days


class DailyCallScheduler:
    def __init__(self) -> None:
        self.scheduler = AsyncIOScheduler(timezone=IST)
        self.agent = RetellCallAgent()

    def start(self) -> None:
        if self.scheduler.running:
            return

        self.scheduler.add_job(
            self.daily_call_job,
            trigger=CronTrigger(hour=9, minute=0, timezone=IST),
            id="daily_call_job",
            name="Daily Post-Discharge Calls",
            replace_existing=True,
            max_instances=1,
        )
        self.scheduler.add_job(
            self.retry_missed_calls_job,
            trigger=CronTrigger(hour=11, minute=0, timezone=IST),
            id="retry_missed_calls_job",
            name="Retry Missed Calls",
            replace_existing=True,
            max_instances=1,
        )

        self.scheduler.start()
        logger.info("✅ Scheduler started — daily calls at 09:00 IST")
        try:
            loop = asyncio.get_running_loop()
            task = loop.create_task(self.reload_scheduled_patients())
            task.add_done_callback(self._log_background_task_exception)
        except RuntimeError:
            logger.warning("No running event loop found to reload per-patient schedules at startup")

    def stop(self) -> None:
        if not self.scheduler.running:
            return
        self.scheduler.shutdown(wait=False)
        logger.info("🛑 Scheduler shutdown complete")

    async def daily_call_job(self) -> Dict[str, Any]:
        patients = await get_patients_due_for_call_today()
        logger.info("📋 Daily batch started. Patients due today: %s", len(patients))

        calls_initiated = 0
        calls_skipped = 0
        calls_failed = 0

        for patient in patients:
            try:
                if bool(getattr(patient, "daily_calls_enabled", False)):
                    calls_skipped += 1
                    logger.info(
                        "⏭️ Skipping %s in default batch: custom daily schedule enabled",
                        patient.name,
                    )
                    continue

                doctor = await get_doctor(str(patient.doctor_id))
                recovery_day = _compute_recovery_day(patient.discharge_date)
                call_history = await get_patient_call_history(str(patient.id))
                await self.agent.initiate_call(patient, doctor, recovery_day, call_history)
                calls_initiated += 1

                logger.info("📞 Call initiated for %s (Day %s)", patient.name, recovery_day)
                await asyncio.sleep(3)
            except Exception:  # noqa: BLE001
                calls_failed += 1
                logger.exception("❌ Scheduled call failed for patient_id=%s", patient.id)

        summary = {
            "date": date.today().isoformat(),
            "total_patients_due": len(patients),
            "calls_initiated": calls_initiated,
            "calls_skipped": calls_skipped,
            "calls_failed": calls_failed,
            "high_risk_patients": [],
        }
        logger.info("Daily call summary: %s", summary)
        self._print_summary_table(summary)
        return summary

    async def retry_missed_calls_job(self) -> Dict[str, int]:
        todays_logs = await get_todays_calls()
        missed_logs = [log for log in todays_logs if log.status == "no_answer"]

        retried = 0
        skipped = 0

        for log in missed_logs:
            try:
                patient = await get_patient(str(log.patient_id))
                if not patient.is_active:
                    skipped += 1
                    continue

                doctor = await get_doctor(str(patient.doctor_id))
                recovery_day = _compute_recovery_day(patient.discharge_date)
                call_history = await get_patient_call_history(str(patient.id))

                await self.agent.initiate_call(patient, doctor, recovery_day, call_history)
                retried += 1
                logger.info("🔄 Retry call for %s", patient.name)
                await asyncio.sleep(5)
            except Exception:  # noqa: BLE001
                logger.exception("❌ Retry failed for call_log_id=%s", log.id)

        logger.info("Retry batch finished. retried=%s skipped=%s total_no_answer=%s", retried, skipped, len(missed_logs))
        return {"retried": retried, "skipped": skipped, "total_no_answer": len(missed_logs)}

    async def _run_single_patient_call(self, patient_id: str) -> Dict[str, Any]:
        patient = await get_patient(patient_id)
        if not patient.is_active:
            return {"skipped": True, "reason": "inactive", "patient_name": patient.name}

        recovery_day = _compute_recovery_day(patient.discharge_date)
        if recovery_day > patient.recovery_days:
            await self.cancel_patient_daily_calls(patient_id, patient_name=patient.name)
            return {"skipped": True, "reason": "recovery_complete", "patient_name": patient.name}

        doctor = await get_doctor(str(patient.doctor_id))
        call_history = await get_patient_call_history(str(patient.id))
        vapi_call_id = await self.agent.initiate_call(patient, doctor, recovery_day, call_history)
        logger.info("📞 Custom daily call initiated for %s (Day %s)", patient.name, recovery_day)
        return {"patient_name": patient.name, "vapi_call_id": vapi_call_id, "recovery_day": recovery_day}

    @staticmethod
    def _parse_daily_time(value: Optional[str]) -> tuple[int, int]:
        raw = (value or "").strip()
        if not raw:
            return (9, 0)
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                parsed = datetime.strptime(raw, fmt)
                return (parsed.hour, parsed.minute)
            except ValueError:
                continue
        return (9, 0)

    def schedule_patient_daily_calls(self, patient: Any) -> None:
        patient_id = str(patient.id)
        hour, minute = self._parse_daily_time(getattr(patient, "daily_call_time", None))
        job_id = f"daily-patient-{patient_id}"

        self.scheduler.add_job(
            self._run_single_patient_call,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=IST),
            id=job_id,
            name=f"Daily Call for {patient.name}",
            replace_existing=True,
            max_instances=1,
            kwargs={"patient_id": patient_id},
        )
        logger.info(
            "📅 Daily calls scheduled for %s at %02d:%02d IST (job_id=%s)",
            patient.name,
            hour,
            minute,
            job_id,
        )

    async def cancel_patient_daily_calls(
        self,
        patient_id: str,
        patient_name: Optional[str] = None,
    ) -> None:
        job_id = f"daily-patient-{patient_id}"
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)
        name = patient_name
        if not name:
            try:
                patient = await get_patient(patient_id)
                name = patient.name
            except Exception:  # noqa: BLE001
                name = patient_id
        logger.info("📅 Daily calls cancelled for %s", name)

    async def reload_scheduled_patients(self) -> Dict[str, int]:
        patients = await get_patients_with_daily_calls_enabled()
        scheduled_count = 0
        for patient in patients:
            self.schedule_patient_daily_calls(patient)
            scheduled_count += 1
        logger.info("🔁 Reloaded per-patient daily schedules: %s", scheduled_count)
        return {"scheduled": scheduled_count}

    @staticmethod
    def _log_background_task_exception(task: asyncio.Task[Any]) -> None:
        try:
            task.result()
        except Exception:  # noqa: BLE001
            logger.exception("Failed to reload per-patient daily schedules at startup")

    async def trigger_manual_call(self, patient_id: str) -> Dict[str, Any]:
        patient = await get_patient(patient_id)
        doctor = await get_doctor(str(patient.doctor_id))
        recovery_day = _compute_recovery_day(patient.discharge_date)
        call_history = await get_patient_call_history(str(patient.id))
        vapi_call_id = await self.agent.initiate_call(patient, doctor, recovery_day, call_history)
        return {
            "patient_name": patient.name,
            "vapi_call_id": vapi_call_id,
            "recovery_day": recovery_day,
        }

    def schedule_one_time_call(self, patient_id: str, scheduled_at: datetime) -> Dict[str, Any]:
        job_id = f"one-time-patient-{patient_id}-{int(scheduled_at.timestamp())}"
        self.scheduler.add_job(
            self._run_single_patient_call,
            trigger=DateTrigger(run_date=scheduled_at),
            id=job_id,
            name=f"One-time call for {patient_id}",
            replace_existing=True,
            kwargs={"patient_id": patient_id},
        )
        return {"job_id": job_id, "scheduled_at": scheduled_at.isoformat()}

    def get_scheduler_status(self) -> Dict[str, Any]:
        jobs: List[Dict[str, Optional[str]]] = []
        for job in self.scheduler.get_jobs():
            jobs.append(
                {
                    "id": job.id,
                    "name": job.name,
                    "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                }
            )

        next_daily_call = None
        daily_job = self.scheduler.get_job("daily_call_job")
        if daily_job and daily_job.next_run_time:
            next_daily_call = daily_job.next_run_time.isoformat()

        return {
            "running": self.scheduler.running,
            "jobs": jobs,
            "next_daily_call": next_daily_call,
            "timezone": "Asia/Kolkata",
        }

    @staticmethod
    def _print_summary_table(summary: Dict[str, Any]) -> None:
        rows = [
            ("date", summary.get("date")),
            ("total_patients_due", summary.get("total_patients_due")),
            ("calls_initiated", summary.get("calls_initiated")),
            ("calls_skipped", summary.get("calls_skipped")),
            ("calls_failed", summary.get("calls_failed")),
            ("high_risk_patients", summary.get("high_risk_patients")),
        ]
        width = max(len(key) for key, _ in rows)

        print("\n+----------------------+------------------------------+")
        print("| Daily Batch Summary  | Value                        |")
        print("+----------------------+------------------------------+")
        for key, value in rows:
            left = key.ljust(width)
            right = str(value)
            print(f"| {left} | {right[:28].ljust(28)} |")
        print("+----------------------+------------------------------+\n")
