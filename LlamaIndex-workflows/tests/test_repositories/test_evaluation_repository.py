from collections import Counter
from pathlib import Path

from devops_rag.repositories.evaluation_repository import load_evaluation_dataset

ROOT = Path(__file__).resolve().parents[2]


def test_real_question_dataset_contains_all_required_categories() -> None:
    dataset = load_evaluation_dataset(
        ROOT / "evaluation/incident_questions.json", ROOT / "data/sources.json"
    )
    counts = Counter(case.kind for case in dataset.questions)
    assert len(dataset.questions) == 25
    assert counts == {"answerable": 20, "ambiguous": 3, "out_of_corpus": 2}
    categories = Counter(
        case.category for case in dataset.questions if case.kind == "answerable"
    )
    assert categories == {
        "oomkilled": 4,
        "crashloopbackoff": 4,
        "pending": 4,
        "imagepullbackoff": 4,
        "service-connectivity": 4,
    }
