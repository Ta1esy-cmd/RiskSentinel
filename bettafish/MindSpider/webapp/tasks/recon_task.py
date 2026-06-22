"""Phase 1 reconnaissance Celery task — runs ReconAgent to generate keywords."""
from ..celery_app import celery


@celery.task(bind=True, name="webapp.tasks.recon_task.run_recon", queue="crawl")
def run_recon(self, task_id: str):
    """Run Phase 1 recon: analyze query, sample, generate keywords."""
    from ..app import create_app
    from ..models.task import CrawlTask
    from ..services.recon_agent import ReconAgent

    app = create_app()
    with app.app_context():
        db = app.extensions["sqlalchemy"]
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if not task:
            return {"error": f"Task {task_id} not found"}

        task.status = "analyzing"
        from datetime import datetime
        task.started_at = datetime.now()
        db.session.commit()

        try:
            import json
            platforms = json.loads(task.platforms) if isinstance(task.platforms, str) else task.platforms

            agent = ReconAgent()
            result = agent.run(
                topic=task.topic,
                agent_type=task.agent_type,
                platforms=platforms,
            )

            task.analysis = {
                "analysis": result["analysis"],
                "samples": result["samples"],
                "sampled_content_count": result.get("sampled_content_count", 0),
                "synthesis": result["synthesis"],
            }
            task.keywords = result["keywords"]
            task.status = "awaiting_keywords"
            task.progress = 0
            db.session.commit()

            return {"task_id": task_id, "status": "awaiting_keywords", "keywords": result["keywords"]}

        except Exception as e:
            task.status = "failed"
            task.error_message = f"Phase 1 analysis failed: {e}"
            task.completed_at = datetime.now()
            db.session.commit()
            raise
