import hashlib
import uuid
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.data.contracts import Contract, Scenario
from db.models import ApplicationLog, Dataset, Deployment, MetricSample, Service, utcnow

SCENARIOS = ("faulty-deployment", "database-slowdown", "insufficient-evidence")


def dataset_id(slug: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"incident-assistant/demo-dataset/{slug}")


def service_id(name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"incident-assistant/service/{name}")


class SeedReport(Contract):
    slug: str
    dataset_id: uuid.UUID
    status: str
    deployments: int
    logs: int
    metrics: int


def read_scenario(path: Path) -> Scenario:
    if path.stat().st_size > 2_000_000:
        raise ValueError("Scenario source exceeds the 2 MB limit")
    return Scenario.model_validate_json(path.read_text(encoding="utf-8"))


def seed_scenario(db: Session, scenario: Scenario, *, reset: bool = False) -> SeedReport:
    identifier = dataset_id(scenario.slug)
    fingerprint = hashlib.sha256(scenario.model_dump_json().encode()).hexdigest()
    report = SeedReport(
        slug=scenario.slug,
        dataset_id=identifier,
        status="seeded",
        deployments=len(scenario.deployments),
        logs=len(scenario.logs),
        metrics=len(scenario.metrics),
    )
    with db.begin_nested():
        existing = db.scalar(select(Dataset).where(Dataset.id == identifier).with_for_update())
        if existing and not reset:
            if existing.content_hash != fingerprint:
                raise ValueError("Scenario changed; use --reset to replace only this demo dataset")
            return report.model_copy(update={"status": "unchanged"})
        if existing:
            for model in (ApplicationLog, MetricSample, Deployment):
                db.execute(delete(model).where(model.dataset_id == identifier))
            existing.content_hash = fingerprint
            existing.title = scenario.title
            existing.starts_at = scenario.time_range.start
            existing.ends_at = scenario.time_range.end
            existing.seeded_at = utcnow()
        else:
            db.add(
                Dataset(
                    id=identifier,
                    slug=scenario.slug,
                    title=scenario.title,
                    content_hash=fingerprint,
                    starts_at=scenario.time_range.start,
                    ends_at=scenario.time_range.end,
                )
            )
        for service in scenario.services:
            registered = db.get(Service, service_id(service.name))
            if registered:
                if (registered.description, registered.owner_team) != (
                    service.description,
                    service.owner_team,
                ):
                    raise ValueError(
                        "Shared service metadata differs; update the service registry explicitly"
                    )
            else:
                db.add(Service(id=service_id(service.name), **service.model_dump()))
        db.flush()
        for entry in scenario.deployments:
            values = entry.model_dump(exclude={"key", "service"})
            db.add(
                Deployment(
                    id=uuid.uuid5(identifier, entry.key),
                    dataset_id=identifier,
                    source_key=entry.key,
                    service_id=service_id(entry.service),
                    **values,
                )
            )
        db.flush()
        for log in scenario.logs:
            values = log.model_dump(exclude={"key", "service", "deployment_key"})
            db.add(
                ApplicationLog(
                    dataset_id=identifier,
                    source_key=log.key,
                    service_id=service_id(log.service),
                    deployment_id=uuid.uuid5(identifier, log.deployment_key)
                    if log.deployment_key
                    else None,
                    **values,
                )
            )
        for metric in scenario.metrics:
            values = metric.model_dump(exclude={"key", "service"})
            db.add(
                MetricSample(
                    dataset_id=identifier,
                    source_key=metric.key,
                    service_id=service_id(metric.service),
                    **values,
                )
            )
        db.flush()
    return report
