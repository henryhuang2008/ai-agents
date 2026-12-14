"""Rewrite the email draft defined below."""

import logging
import sys
from io import TextIOWrapper
from pathlib import Path
from time import perf_counter

from email_rewriter.core.settings import ConfigurationError, load_keys, load_settings
from email_rewriter.integrations.litellm_router import ProviderUnavailable, build_router
from email_rewriter.workflow import RewriteUnavailable, rewrite_draft

DRAFT = """Hi, could we move our Friday meeting to Monday? I have a conflict. Thanks!"""

_LOG = logging.getLogger("email_rewriter")


def main() -> int:
    if not DRAFT.strip():
        print("Set DRAFT to an email draft in main.py.", file=sys.stderr)
        return 2

    try:
        settings = load_settings(Path(__file__).resolve().with_name("config.yaml"))
        keys = load_keys(settings)
    except ConfigurationError as exc:
        print(exc, file=sys.stderr)
        return 2

    if keys.missing:
        print(
            f"Set {', '.join(keys.missing)} to enable the other configured models.",
            file=sys.stderr,
        )

    started = perf_counter()
    try:
        generator = build_router(settings, keys)
        reply = rewrite_draft(DRAFT, settings, generator.complete)
    except ProviderUnavailable as exc:
        _LOG.warning("outcome=unavailable error=%s", exc.kind)
        print(
            "Rewrite unavailable. Check provider access and try again.", file=sys.stderr
        )
        return 1
    except RewriteUnavailable as exc:
        print(exc, file=sys.stderr)
        return 1

    _LOG.info(
        "outcome=success model=%s fallback=%s elapsed_ms=%.0f "
        "input_tokens=%s output_tokens=%s estimated_cost_usd=%s cache_hit=%s",
        reply.model,
        reply.used_fallback,
        (perf_counter() - started) * 1000,
        reply.input_tokens,
        reply.output_tokens,
        f"{reply.estimated_cost_usd:.9g}"
        if reply.estimated_cost_usd is not None
        else None,
        reply.cache_hit,
    )
    print(reply.text)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper) and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    handler = logging.StreamHandler()
    _LOG.addHandler(handler)
    _LOG.setLevel(logging.INFO)
    _LOG.propagate = False
    raise SystemExit(main())
