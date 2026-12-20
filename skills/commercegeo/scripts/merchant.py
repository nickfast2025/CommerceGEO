"""Local merchant intake. Reuse the standalone scorer for every input format."""

import argparse
import json
from pathlib import Path
import sys

if __package__:
    from . import audit, intake, workbook
else:
    import audit
    import intake
    import workbook


MAX_BYTES = workbook.MAX_BYTES


def load_json(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=audit._unique,
                      parse_float=audit._finite, parse_constant=audit._reject_number)


def sections(data):
    """Convert a saved case into editable fields without discarding its optional metadata."""
    if not isinstance(data, dict):
        raise ValueError("请导入一个完整的 JSON 案例。")
    if "payload" in data and "report" in data:
        if data.get("warnings"):
            raise ValueError("这份报告有待确认的输入，请修改原始输入后再检查。")
        data = data["payload"]
    audit.audit(data)
    products = ",\n".join(json.dumps(p, ensure_ascii=False) for p in data["products"])
    return {"requirements": json.dumps(data["constraints"], ensure_ascii=False),
            "products": "[\n" + products + "\n]",
            "answers": json.dumps(data["answers"], ensure_ascii=False, indent=2)
            if data.get("answers") else "",
            "target": data.get("target", ""), "unclear": data.get("needs_clarification", False)}


def import_data(raw, kind):
    if len(raw) > MAX_BYTES:
        raise ValueError("文件过大，最多 5 MB。")
    if kind == "xlsx":
        return workbook.read_workbook(raw)
    if kind == "json":
        return sections(load_json(raw))
    if kind in ("csv", "tsv"):
        return {"products": raw.decode("utf-8-sig")}
    raise ValueError("支持 .xlsx、UTF-8 CSV、TSV 及完整 JSON 案例。")


def check(fields):
    if not isinstance(fields, dict) or set(fields) - {
        "requirements", "products", "answers", "target", "unclear"
    }:
        raise ValueError("检查资料的字段不正确。")
    args = [fields.get(k, "") for k in ("requirements", "products", "answers", "target")]
    if any(not isinstance(s, str) for s in args) or type(fields.get("unclear", False)) is not bool:
        raise ValueError("请检查输入格式。")
    if not args[1].strip():
        raise ValueError("请先粘贴商品目录，或导入 Excel。")
    payload, warnings = intake.parse_case(*args[:3])
    if args[3].strip():
        payload["target"] = args[3].strip()
    if fields.get("unclear"):
        payload["needs_clarification"] = True
    report = audit.audit(payload)
    if warnings:
        for row in report["results"]:
            if row["verdict"] == "pass":
                row.update(verdict="review", needs_review=True)
    # A parser warning cannot be cancelled by a passing score on the subset we recognized.
    verdicts = {row["verdict"] for row in report["results"]}
    verdict = ("block" if "block" in verdicts else
               "review" if warnings or "review" in verdicts else
               "pass" if verdicts else "catalog")
    return {"verdict": verdict, "warnings": warnings, "payload": payload, "report": report}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", nargs="?", help="XLSX, JSON case or UTF-8 CSV/TSV catalog")
    cli.add_argument("--template", type=Path, help="Create an editable .xlsx example")
    cli.add_argument("--requirements", help="Override the buyer requirements")
    cli.add_argument("--answers", type=Path, help="Read a UTF-8 answer text/table separately")
    cli.add_argument("--lang", choices=("zh", "en"), default="zh")
    cli.add_argument("--format", choices=("json", "text"), default="text")
    cli.add_argument("--fail-on-issue", action="store_true")
    args = cli.parse_args()
    try:
        if args.template:
            if args.file or args.template.suffix.lower() != ".xlsx":
                cli.error("Use --template with a new .xlsx path and no input file")
            content = workbook.template()
            with args.template.open("xb") as f:
                f.write(content)
            return
        if not args.file:
            cli.error("Supply a file or --template")
        path = Path(args.file)
        with path.open("rb") as f:
            fields = import_data(f.read(MAX_BYTES + 1), path.suffix.lower()[1:])
        if args.requirements is not None:
            fields["requirements"] = args.requirements
        if args.answers:
            fields["answers"] = args.answers.read_text(encoding="utf-8-sig")
        result = check(fields)
        if args.format == "json":
            print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        else:
            for warning in result["warnings"]:
                print("[!]", warning)
            print(audit.render(result["report"], args.lang))
            if result["warnings"]:
                print("仅检查已识别的内容，请先核实警告。" if args.lang == "zh" else
                      "Partial check only. Review input warnings before use.")
        if args.fail_on_issue and result["verdict"] != "pass":
            sys.exit(1)
    except (ValueError, RecursionError, OSError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
