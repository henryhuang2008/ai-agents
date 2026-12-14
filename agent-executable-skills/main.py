"""Run a business skill using the settings below."""

import asyncio
import json
import sys

from business_skill_runner.config import ConfigurationError, load_settings
from business_skill_runner.mcp_client import MCPClientError
from business_skill_runner.policy.schemas import ISODate
from business_skill_runner.runner import run, save_result
from pydantic import TypeAdapter, ValidationError


COMPANY_ID = "DEMO-CO"
REQUEST = "Review invoice INV-1042 for supplier SUP-018 under the sample policy."
AGENT_SKILL = None  # Let the agent choose the skill.
MCP_URL = None  # Use MCP_SSE_URL or the local default.
REVIEW_ON = None  # Use the dataset's review date, or set "YYYY-MM-DD".
OUTPUT = None  # Use a generated filename, or set a path inside runs/.


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if len(sys.argv) > 1:
            raise ConfigurationError("Edit the settings at the top of main.py and run it without arguments.")
        settings = load_settings(mcp_url=MCP_URL)
        review_on = TypeAdapter(ISODate).validate_python(REVIEW_ON) if REVIEW_ON is not None else None
        value = asyncio.run(run(
            settings,
            company_id=COMPANY_ID,
            request=REQUEST,
            skill_name=AGENT_SKILL,
            review_on=review_on,
        ))
        path = save_result(value, OUTPUT)
        print(json.dumps({**value, "audit_file": str(path)}, indent=2, ensure_ascii=False))
        return 0
    except (ConfigurationError, MCPClientError) as error:
        print(json.dumps({"response_type": "error", "message": str(error)}))
        return 1
    except ValidationError:
        print(json.dumps({"response_type": "error", "message": "Invalid configuration or structured data."}))
        return 1
    except Exception as error:
        print(json.dumps({"response_type": "error", "message": f"Execution failed ({type(error).__name__}); no business decision was produced."}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
