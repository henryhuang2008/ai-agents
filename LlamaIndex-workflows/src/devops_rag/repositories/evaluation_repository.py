from pathlib import Path

from pydantic import ValidationError

from devops_rag.models.evaluation import EvaluationDataset
from devops_rag.repositories.source_repository import SourceError, SourceRepository


def _read_dataset(path: Path) -> EvaluationDataset:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise SourceError(f"Cannot read evaluation dataset {path}: {error}") from error
    try:
        return EvaluationDataset.model_validate_json(text)
    except ValidationError as error:
        raise SourceError(f"Invalid evaluation dataset {path}: {error}") from error


def load_evaluation_dataset(path: Path, manifest_path: Path) -> EvaluationDataset:
    dataset = _read_dataset(path)
    sources = {
        source.document_id
        for source in SourceRepository().load_manifest(manifest_path).sources
    }
    expected = {
        document_id
        for case in dataset.questions
        for document_id in case.expected_document_ids
    }
    if unknown := expected - sources:
        raise SourceError(
            f"Evaluation references unknown document IDs: {sorted(unknown)}"
        )
    return dataset
