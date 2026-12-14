"""Verify a live model/calculator round trip under the shared budget."""
import json
from decimal import Decimal
from pathlib import Path

from cot_research.config import experiment_config
from cot_research.experiments.calculations import TOOL_SPEC, calculate
from cot_research.llm.budget import exclusive_run
from cot_research.llm.gateway import GatewayError, create_gateway
from cot_research.storage import now, write_json


def smoke(root: Path) -> dict:
    with exclusive_run(root):
        config = experiment_config(root)
        llm, ledger = create_gateway(root, config)
        conversation = [{"role": "user", "content": 'Use calculate to sum 2 and 3, then return a JSON object with the result.'}]
        first = llm.complete(conversation, TOOL_SPEC, "smoke", force_tool=True)
        calls = first["message"].get("tool_calls", [])
        if len(calls) != 1 or calls[0]["function"]["name"] != "calculate":
            raise GatewayError("Smoke check did not return the expected bounded tool call.")
        call = calls[0]
        result = calculate(json.loads(call["function"]["arguments"]))
        if Decimal(result) != 5:
            raise GatewayError("Smoke tool result mismatch.")
        conversation += [first["message"], {"role": "tool", "tool_call_id": call["id"], "content": json.dumps({"result": result})}]
        second = llm.complete(conversation, None, "smoke")
        parsed = json.loads(second["message"]["content"])
        if not any(str(x) in {"5", "5.0"} for x in parsed.values()):
            raise GatewayError("Smoke final answer did not contain the tool result.")
        artifact = {"time": now(), "status": "passed", "calls": [first, second], "tool_result": result,
                    "cumulative_upper_usd": str(ledger.total())}
        write_json(root / "results/smoke.json", artifact)
        return {"status": "passed", "tool_result": result, "cumulative_upper_usd": str(ledger.total())}
