from datetime import datetime, timezone
import logging

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.document import DocumentProcessingJob
from app.services.document_service import process_document_ocr
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=2)
def process_document_task(self, document_id: int, job_id: int | None = None) -> str:
    with SessionLocal() as db:
        job = None
        if job_id is not None:
            job = db.scalar(select(DocumentProcessingJob).where(DocumentProcessingJob.id == job_id))
        if job:
            job.status = "PROCESSING"
            job.attempts += 1
            job.started_at = datetime.now(timezone.utc)
            db.commit()

        try:
            process_document_ocr(db, document_id=document_id)
            if job:
                job.status = "COMPLETED"
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
            return "COMPLETED"
        except Exception as exc:
            logger.exception("OCR processing failed for document_id=%s", document_id)
            if job:
                job.status = "FAILED"
                job.error_message = str(exc)[:1000]
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
            return "FAILED"


@celery_app.task
def generate_expiry_reminders_task(days_list: list[int] | None = None) -> int:
    from app.api.v1.reminders import generate_expiry_reminders_sync
    with SessionLocal() as db:
        return generate_expiry_reminders_sync(db, days_list)
