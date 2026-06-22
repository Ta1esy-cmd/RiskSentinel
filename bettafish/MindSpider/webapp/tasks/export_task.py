"""Celery export task."""
import os
import json
import csv
from pathlib import Path

from ..celery_app import celery


EXPORTS_DIR = Path(__file__).resolve().parents[1] / "exports"


@celery.task(bind=True, name="webapp.tasks.export_task.run_export", queue="export")
def run_export(self, export_id: str, export_format: str, filters: dict, fields: list):
    """Execute data export in background."""
    os.makedirs(EXPORTS_DIR, exist_ok=True)

    # Stub: export empty dataset for now.
    # Real implementation will query data with filters in Task 8.
    filepath = EXPORTS_DIR / f"{export_id}.{export_format}"

    if export_format == "json":
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(
                {"data": [], "filters": filters, "fields": fields},
                f,
                ensure_ascii=False,
                indent=2,
            )
    elif export_format in ("csv", "excel"):
        csv_path = filepath.with_suffix(".csv")
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields or ["id"])
            writer.writeheader()

    return {"export_id": export_id, "status": "completed", "filepath": str(filepath)}
