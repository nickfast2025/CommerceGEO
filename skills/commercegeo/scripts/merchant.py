"""Local merchant intake. Reuse the standalone scorer for every input format."""

import argparse
import json
from pathlib import Path
import sys

if __package__:
    from . import audit, compare, intake, workbook
else:
    import audit
    import compare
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
    metadata = {}
    if "payload" in data and "report" in data:
        if data.get("warnings"):
            raise ValueError("这份报告有待确认的输入，请修改原始输入后再检查。")
        if data.get("currency") in ("CNY", "USD"):
            metadata["currency"] = data["currency"]
        data = data["payload"]
    audit.audit(data)
    products = ",\n".join(json.dumps(p, ensure_ascii=False) for p in data["products"])
    return {**metadata, "requirements": json.dumps(data["constraints"], ensure_ascii=False),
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
        "requirements", "products", "answers", "target", "unclear", "currency"
    }:
        raise ValueError("检查资料的字段不正确。")
    args = [fields.get(k, "") for k in ("requirements", "products", "answers", "target")]
    if any(not isinstance(s, str) for s in args) or type(fields.get("unclear", False)) is not bool:
        raise ValueError("请检查输入格式。")
    if not args[1].strip():
        raise ValueError("请先粘贴商品目录，或导入 Excel。")
    metadata = {}
    payload, warnings = intake.parse_case(*args[:3], metadata=metadata)
    unit = fields.get("currency")
    if unit is not None:
        if unit not in ("CNY", "USD") or metadata.get("currency", unit) != unit:
            raise ValueError("当前价格与导入记录的币种不同，请核实后重试。")
        metadata["currency"] = unit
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
    return {**metadata, "verdict": verdict, "warnings": warnings, "payload": payload, "report": report}


def review(options):
    """Recheck supplied inputs for both snapshots, never accepting cached verdicts."""
    if not isinstance(options, dict) or set(options) - {"current", "baseline", "pair"}:
        raise ValueError("请提供本次资料、可选的修改前资料和两款商品编号。")
    result = check(options.get("current"))
    if options.get("baseline") is not None:
        result["comparison"] = compare.changes(check(options["baseline"]), result)
    if options.get("pair") is not None:
        pair = options["pair"]
        if (not isinstance(pair, list) or len(pair) != 2
                or not all(isinstance(s, str) and s for s in pair)):
            raise ValueError("请选择两个不同的商品编号。")
        result["rivals"] = compare.rivals(result, *pair)
        result["rivals"].update(target=pair[0], rival=pair[1])
    return result


def _file(path):
    path = Path(path)
    with path.open("rb") as f:
        return import_data(f.read(MAX_BYTES + 1), path.suffix.lower()[1:])


def _summary(table, title, headings):
    print("\n" + title)
    if table["rows"]:
        print("\t".join(("SKU", "项目", *headings)))
        for row in table["rows"]:
            print("\t".join(str(row[k]) for k in ("sku", "field", "before", "after")))
    for note in table["notes"]:
        print("·", note)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", nargs="?", help="XLSX, JSON case or UTF-8 CSV/TSV catalog")
    cli.add_argument("--template", type=Path, help="Create an editable .xlsx example")
    cli.add_argument("--before", type=Path, help="Compare with an earlier catalog or saved report")
    cli.add_argument("--compare-skus", nargs=2, metavar=("MY_SKU", "RIVAL_SKU"),
                     help="Compare two observed SKUs under the same constraints")
    cli.add_argument("--worklist", type=Path, help="Write a new .xlsx action list (Chinese)")
    cli.add_argument("--requirements", help="Override the buyer requirements")
    cli.add_argument("--answers", type=Path, help="Read a UTF-8 answer text/table separately")
    cli.add_argument("--lang", choices=("zh", "en"), default="zh")
    cli.add_argument("--format", choices=("json", "text"), default="text")
    cli.add_argument("--fail-on-issue", action="store_true")
    args = cli.parse_args()
    try:
        if args.template:
            if args.file or args.before or args.compare_skus or args.worklist or args.template.suffix.lower() != ".xlsx":
                cli.error("Use --template with a new .xlsx path and no input file")
            content = workbook.template()
            with args.template.open("xb") as f:
                f.write(content)
            return
        if not args.file:
            cli.error("Supply a file or --template")
        fields = _file(args.file)
        if args.requirements is not None:
            fields["requirements"] = args.requirements
        if args.answers:
            with args.answers.open("rb") as f:
                raw = f.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                cli.error("Answer file exceeds 5 MB")
            fields["answers"] = raw.decode("utf-8-sig")
        result = review({"current": fields, "pair": args.compare_skus,
                         "baseline": _file(args.before) if args.before else None})
        if args.worklist:
            if args.worklist.suffix.lower() != ".xlsx":
                cli.error("Use a new .xlsx path for --worklist")
            content = workbook.rectification(result, result.get("comparison"))
            with args.worklist.open("xb") as f:
                f.write(content)
        if args.format == "json":
            print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        else:
            for warning in result["warnings"]:
                print("[!]", warning)
            print(audit.render(result["report"], args.lang))
            if "comparison" in result:
                _summary(result["comparison"], "修改前后对比", ("修改前", "本次"))
            if "rivals" in result:
                _summary(result["rivals"], "竞品对比", args.compare_skus)
            if result["warnings"]:
                print("仅检查已识别的内容，请先核实警告。" if args.lang == "zh" else
                      "Partial check only. Review input warnings before use.")
        if args.fail_on_issue and result["verdict"] != "pass":
            sys.exit(1)
    except (ValueError, RecursionError, OSError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
