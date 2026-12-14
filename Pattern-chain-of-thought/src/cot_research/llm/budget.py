"""Persistent conservative budget reservations; uncertain requests remain charged."""
import os
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from threading import RLock

from cot_research.config import ConfigurationError
from cot_research.storage import now, read_json, write_json


class BudgetExceeded(RuntimeError):
    pass


class BudgetLedger:
    """Single-process ledger. A batch lock prevents concurrent experiment writers."""

    def __init__(self, path: Path, limit: Decimal, input_rate: Decimal, output_rate: Decimal):
        self.path, self.limit = path, limit
        self.lock = RLock()
        self.input_rate, self.output_rate = input_rate, output_rate
        if not path.exists():
            write_json(path, {"created_at": now(), "requests": [], "policy": "Peak cache-miss upper estimate; not billing reconciliation"})

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (Decimal(input_tokens) * self.input_rate + Decimal(output_tokens) * self.output_rate) / 1_000_000

    def total(self) -> Decimal:
        with self.lock:
            return sum((Decimal(x["charged_usd"]) for x in read_json(self.path)["requests"]), Decimal(0))

    def reserve(self, prompt_bound: int, output_bound: int, label: str) -> str:
        with self.lock:
            return self._reserve(prompt_bound, output_bound, label)

    def _reserve(self, prompt_bound: int, output_bound: int, label: str) -> str:
        amount = self.cost(prompt_bound, output_bound)
        state = read_json(self.path)
        used = sum((Decimal(x["charged_usd"]) for x in state["requests"]), Decimal(0))
        if amount + used > self.limit:
            raise BudgetExceeded("Next request would exceed the authorized cumulative budget.")
        token = uuid4().hex
        state["requests"].append({"id": token, "label": label, "time": now(), "status": "reserved",
                                  "charged_usd": str(amount), "reserved_usd": str(amount)})
        write_json(self.path, state)
        return token

    def settle(self, token: str, prompt_tokens: int | None, completion_tokens: int | None) -> Decimal:
        with self.lock:
            return self._settle(token, prompt_tokens, completion_tokens)

    def _settle(self, token: str, prompt_tokens: int | None, completion_tokens: int | None) -> Decimal:
        state = read_json(self.path)
        entry = next(x for x in state["requests"] if x["id"] == token)
        if prompt_tokens is not None and completion_tokens is not None:
            amount = self.cost(prompt_tokens, completion_tokens)
            if amount > Decimal(entry["reserved_usd"]):
                entry["status"] = "reservation_exceeded_stop"
                entry["charged_usd"] = str(amount)
                write_json(self.path, state)
                raise BudgetExceeded("Provider token usage exceeded reservation; experiment stopped.")
            entry.update(status="usage_received", charged_usd=str(amount), prompt_tokens=prompt_tokens,
                         completion_tokens=completion_tokens)
        else:
            entry["status"] = "usage_missing_reservation_retained"
        write_json(self.path, state)
        return Decimal(entry["charged_usd"])


@contextmanager
def exclusive_run(root: Path):
    """Serialize model workloads that share the persistent spending ledger."""
    lock = root / "results/.runner.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ConfigurationError("Another runner holds results/.runner.lock; inspect its process before removing a stale lock.") from None
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)
