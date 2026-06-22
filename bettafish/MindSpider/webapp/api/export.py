"""Data export REST API."""
import uuid
from pathlib import Path

from flask import Blueprint, request, jsonify, send_file, current_app

export_bp = Blueprint("export", __name__)

EXPORTS_DIR = Path(__file__).resolve().parents[1] / "exports"

VALID_FORMATS = ("json", "csv", "excel")


@export_bp.route("", methods=["POST"])
def create_export():
    """Create an export job and dispatch it via Celery.

    Body::

        {
            "format": "json" | "csv" | "excel",
            "filters": { ... },
            "fields": ["title", "desc", ...]
        }
    """
    data = request.get_json(force=True, silent=True) or {}

    export_format = data.get("format", "json")
    if export_format not in VALID_FORMATS:
        return jsonify({
            "success": False,
            "error": f"format must be one of: {', '.join(VALID_FORMATS)}",
        }), 400

    filters = data.get("filters", {})
    fields = data.get("fields", [])

    export_id = uuid.uuid4().hex[:16]

    # Dispatch Celery task
    try:
        from ..tasks.export_task import run_export
        run_export.delay(export_id, export_format, filters, fields)
    except Exception as exc:
        return jsonify({
            "success": False,
            "error": f"Failed to dispatch export task: {exc}",
        }), 500

    return jsonify({"success": True, "export_id": export_id}), 201


@export_bp.route("/<export_id>/status", methods=["GET"])
def export_status(export_id: str):
    """Check export progress.

    Stub implementation -- always reports ``completed``.  Real implementation
    will check the exports directory for the output file.
    """
    return jsonify({
        "success": True,
        "export_id": export_id,
        "status": "completed",
    })


@export_bp.route("/<export_id>/download", methods=["GET"])
def download_export(export_id: str):
    """Download the exported file.

    Looks for the file in the ``exports/`` directory under the webapp package.
    """
    # Prevent path traversal: export_id must be hex only
    if not export_id.isalnum():
        return jsonify({"success": False, "error": "Invalid export ID"}), 400
    # Try likely extensions
    for ext in ("json", "csv", "xlsx"):
        filepath = EXPORTS_DIR / f"{export_id}.{ext}"
        if filepath.exists():
            content_types = {
                "json": "application/json",
                "csv": "text/csv",
                "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            }
            return send_file(
                str(filepath),
                mimetype=content_types.get(ext, "application/octet-stream"),
                as_attachment=True,
                download_name=filepath.name,
            )

    return jsonify({"success": False, "error": "Export file not found"}), 404
