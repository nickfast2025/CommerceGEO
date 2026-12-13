"""Command line interface for CommerceGEO."""

import argparse
import json
import os
import re
from pathlib import Path

from . import __version__
from .benchmark import DEFAULT_DATA, load_data, select_groups
from .runner import capture, read_run, save
from .scoring import evaluate


def parser():
    cli = argparse.ArgumentParser(prog="python -m commercegeo", description="Benchmark Chinese shopping recommendations")
    cli.add_argument("--version", action="version", version=__version__)
    commands = cli.add_subparsers(dest="command", required=True)
    catalog = argparse.ArgumentParser(add_help=False)
    catalog.add_argument("--data", type=Path, default=DEFAULT_DATA, help="version 1.0 catalog JSON")
    catalog.add_argument("--groups", nargs="+", metavar="ID", help="use only these groups in the catalog, e.g. L01 L02")
    commands.add_parser("validate", parents=[catalog], help="check the catalog and request count")

    run = commands.add_parser("run", parents=[catalog], help="collect independent answers and save progress")
    run.add_argument("--base-url", required=True, help="Chat Completions base URL")
    run.add_argument("--model", required=True, help="model ID")
    run.add_argument("--key-env", help="API key environment variable name (remote default COMMERCEGEO_API_KEY)")
    run.add_argument("--out", type=Path, required=True, help="JSON capture file to create or resume")
    run.add_argument("--seed", type=int, default=42, help="request order seed")
    run.add_argument("--timeout", type=float, default=90, help="timeout per request in seconds")
    run.add_argument("--retry-errors", action="store_true", help="retry previously failed requests")
    run.add_argument("--only-groups", nargs="+", metavar="ID",
                     help="Run selected groups now, preserving the full catalog for later resumption")

    report = commands.add_parser("report", help="build offline HTML and JSON reports from saved responses")
    report.add_argument("inputs", type=Path, nargs="+", help="one or more capture files")
    report.add_argument("--groups", nargs="+", metavar="ID", help="compare selected groups across runs")
    report.add_argument("--out", type=Path, default=Path("runs/report.html"))
    report.add_argument("--sqlite", type=Path, help="optional new SQLite database")
    report.add_argument("--k", type=int, choices=range(1, 5), default=3, help="maximum displayed rank to count")
    return cli


def main():
    cli = parser()
    args = cli.parse_args()
    try:
        if args.command == "report":
            from .report import render

            if args.out.suffix.lower() != ".html":
                raise ValueError("Report filename must end in .html")
            summary = args.out.with_suffix(".json")
            if summary.resolve() in {p.resolve() for p in [*args.inputs, DEFAULT_DATA]}:
                raise ValueError("The summary would overwrite an input. Choose a different name.")
            if summary.exists():
                existing = json.loads(summary.read_text(encoding="utf-8"))
                if not isinstance(existing, dict) or not {"data_hash", "k", "runs", "excluded_questions"} <= existing.keys():
                    raise ValueError("The JSON file contains other data. Choose another name.")
            if args.out.exists() and '<script type="application/json" id="data">{' not in args.out.read_text(encoding="utf-8"):
                raise ValueError("The HTML file contains other data. Choose another name.")
            report = evaluate([read_run(p, args.groups) for p in args.inputs], args.k)
            metrics = {
                **{key: report[key] for key in ("k", "data_hash", "excluded_questions")},
                "runs": [{k: v for k, v in r.items() if k != "rows"} for r in report["runs"]],
            }
            html = render(report)
            if args.sqlite:
                from .warehouse import export_sqlite

                if args.sqlite.suffix.lower() not in {".db", ".sqlite", ".sqlite3"}:
                    raise ValueError("Database filename must end in .sqlite, .sqlite3 or .db")
                args.sqlite.parent.mkdir(parents=True, exist_ok=True)
                export_sqlite(report, args.sqlite)
                print(f"SQLite  |  {args.sqlite}")
            save(args.out, html)
            save(summary, json.dumps(metrics, ensure_ascii=False, indent=2))
            print(f"{args.out}  |  {summary}")
            return

        if getattr(args, "only_groups", None) and args.groups:
            raise ValueError("Use --groups for a subset or --only-groups for a resumable pilot.")
        data = load_data(args.data, args.groups)
        groups = len(select_groups(data, getattr(args, "only_groups", None))["groups"])
        print(f"{groups} groups / {4 * groups} products / {3 * groups} questions / {18 * groups} planned calls")
        if args.command == "validate":
            return

        from .gateway import _endpoint

        _, local = _endpoint(args.base_url)
        env = args.key_env or (None if local else "COMMERCEGEO_API_KEY")
        if env and (not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", env) or not os.environ.get(env)):
            raise ValueError("Missing or invalid environment variable. Pass the variable name only.")
        if args.out.suffix.lower() != ".json" or args.out.resolve() == args.data.resolve():
            raise ValueError("Provide a separate .json path for the capture.")
        run = capture(
            data, args.out, model=args.model, base_url=args.base_url,
            api_key=os.environ[env] if env else "", seed=args.seed,
            timeout=args.timeout, retry_errors=args.retry_errors, only_groups=args.only_groups,
        )
        failed = sum("error" in entry for entry in run["responses"].values())
        print(f"{args.out}  |  {len(run['responses'])} recorded, {failed} request or parsing errors")
        if failed:
            cli.exit(1)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
