from app.db.session import SessionLocal
from app.services.ingest import process_document
from app.tasks.celery_app import celery_app


@celery_app.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def process_document_task(self, document_id: str, job_id: str) -> None:
    db = SessionLocal()
    try:
        process_document(db, document_id, job_id)
    finally:
        db.close()

