import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from ticket_assistant.prompt_store import DEFAULT_PROMPTS_DIR
from ticket_assistant.service import analyze_ticket


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze a support ticket with versioned prompts")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--ticket", help="Ticket text supplied directly")
    source.add_argument("--ticket-file", type=Path, help="UTF-8 text file containing the ticket")
    return parser


def main(argv: list[str] | None = None, client=None) -> int:
    load_dotenv(override=False)
    args = build_parser().parse_args(argv)

    if args.ticket is not None:
        ticket = args.ticket
    else:
        try:
            ticket = args.ticket_file.read_text(encoding="utf-8")
        except FileNotFoundError:
            print(f"error: ticket file not found: {args.ticket_file}", file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"error: cannot read ticket file {args.ticket_file}: {exc}", file=sys.stderr)
            return 1
        except UnicodeDecodeError as exc:
            print(f"error: ticket file is not valid UTF-8: {args.ticket_file}: {exc}", file=sys.stderr)
            return 1

    if not ticket.strip():
        print("error: ticket text must not be blank", file=sys.stderr)
        return 1

    try:
        analysis = analyze_ticket(ticket, prompts_dir=DEFAULT_PROMPTS_DIR, client=client)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
