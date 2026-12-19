import pytest

from devops_rag.lib.providers import BailianRequestBudget, BailianRequestBudgetExceeded


def test_bailian_budget_rejects_a_sixth_request() -> None:
    budget = BailianRequestBudget(limit=5)
    for _ in range(5):
        budget.claim()
    with pytest.raises(BailianRequestBudgetExceeded, match="budget reached"):
        budget.claim()
    assert budget.used == 5
