import argparse

from hitl.service.approvals import list_pending, review_approval, show_recovery, show_status
from hitl.service.support import run_support
from hitl.config import get_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Human-in-the-loop approval workflow")
    parser.add_argument(
        "--reviewer",
        default=get_settings().hitl_reviewer_id,
        help="Reviewer identity recorded for decisions",
    )
    subparsers = parser.add_subparsers(dest="command")

    support = subparsers.add_parser("support", help="Start an order support request")
    support.add_argument("request", nargs="*", help="Support request containing an order ID")

    subparsers.add_parser("list", help="List pending approvals")
    review = subparsers.add_parser("review", help="Approve or reject an existing approval")
    review.add_argument("approval_id")

    status = subparsers.add_parser("status", help="Show workflow status")
    status.add_argument("workflow_id")

    subparsers.add_parser("recovery", help="Show recovery snapshot")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command in {None, "support"}:
            request = " ".join(args.request).strip() if args.command == "support" else input(
                "Enter an order-support request: "
            ).strip()
            run_support(request, args.reviewer)
        elif args.command == "list":
            list_pending()
        elif args.command == "review":
            review_approval(args.approval_id, args.reviewer)
        elif args.command == "status":
            show_status(args.workflow_id)
        elif args.command == "recovery":
            show_recovery()
        else:
            parser.print_help()
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return 130
    except Exception as error:
        print(f"Error: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
