import json
from pathlib import Path
from uuid import uuid4


class SyntheticTools:
    def __init__(self, fixtures_path: str | Path):
        self.fixtures_path = Path(fixtures_path)
        self.tickets_path = self.fixtures_path.parent / "tickets.json"

    def lookup_subscription(self, user_id: str) -> dict:
        customers = json.loads((self.fixtures_path).read_text(encoding="utf-8"))
        fixture = next((item for item in customers if item["user_id"] == user_id), None)
        if fixture is None:
            return {"ok": False, "error": "unknown_account"}
        return {"ok": True, "subscription": fixture["subscription"]}

    def create_ticket(self, user_id: str, reason: str, idempotency_key: str | None = None) -> dict:
        tickets = (
            json.loads(self.tickets_path.read_text(encoding="utf-8"))
            if self.tickets_path.exists()
            else []
        )
        key = idempotency_key or str(uuid4())
        existing = next((ticket for ticket in tickets if ticket["idempotency_key"] == key), None)
        if existing:
            return {"ok": True, "ticket": existing, "duplicate": True}
        ticket = {
            "id": f"TKT-{len(tickets) + 1001}",
            "user_id": user_id,
            "reason": reason,
            "idempotency_key": key,
            "status": "open",
        }
        tickets.append(ticket)
        self.tickets_path.write_text(json.dumps(tickets, indent=2), encoding="utf-8")
        return {"ok": True, "ticket": ticket, "duplicate": False}
