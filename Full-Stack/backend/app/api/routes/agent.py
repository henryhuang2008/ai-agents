from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.tools.common import aware
from app.core.config import get_settings
from app.core.security import get_current_user
from app.llm.errors import GatewayError
from app.llm.registry import resolve_model
from db.models import ApplicationLog, Dataset, MetricSample, Service, User
from db.session import get_db

router = APIRouter(prefix="/agent", tags=["agent"])


@router.get("/options")
def options(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    issue: str | None = None
    try:
        resolve_model(get_settings())
    except GatewayError as error:
        issue = str(error)
    datasets = []
    for dataset in db.scalars(select(Dataset).order_by(Dataset.title).limit(50)):
        services = []
        for service, environment in db.execute(
            select(Service, MetricSample.environment)
            .join(MetricSample, MetricSample.service_id == Service.id)
            .where(
                MetricSample.dataset_id == dataset.id,
            )
            .distinct()
            .order_by(Service.name, MetricSample.environment)
        ):
            samples = list(
                db.scalars(
                    select(MetricSample)
                    .where(
                        MetricSample.dataset_id == dataset.id,
                        MetricSample.service_id == service.id,
                        MetricSample.environment == environment,
                    )
                    .order_by(MetricSample.window_start)
                    .limit(5001)
                )
            )
            if not samples or len(samples) > 5000:
                continue
            latest_log = db.scalar(
                select(func.max(ApplicationLog.occurred_at)).where(
                    ApplicationLog.dataset_id == dataset.id,
                    ApplicationLog.service_id == service.id,
                    ApplicationLog.environment == environment,
                )
            )
            observed_end = max(
                aware(sample.window_start) + timedelta(seconds=sample.window_seconds)
                for sample in samples
            )
            if latest_log:
                observed_end = max(observed_end, aware(latest_log) + timedelta(seconds=1))
            services.append(
                {
                    "service": service.name,
                    "environment": environment,
                    "time_range": {
                        "start": aware(samples[0].window_start).isoformat(),
                        "end": min(observed_end, aware(dataset.ends_at)).isoformat(),
                    },
                }
            )
        datasets.append({"id": str(dataset.id), "title": dataset.title, "services": services})
    return {"available": issue is None, "setup_message": issue, "datasets": datasets}
