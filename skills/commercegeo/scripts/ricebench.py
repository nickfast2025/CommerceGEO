"""Replay fixed specifications or grade a complete, independently supplied answer set."""

import argparse
import json
from collections import Counter
from pathlib import Path

if __package__:
    from . import audit
else:
    import audit


DATA = Path(__file__).resolve().parents[1] / "assets" / "rice.json"
STATES = {"eligible": "pass", "excluded": "block", "unverified": "review"}
LANGS = ("en", "zh", "ja", "pt")


def replay():
    """No invented stock. This benchmark checks only the requested specifications."""
    data = json.loads(DATA.read_text(encoding="utf-8"), object_pairs_hook=audit._unique)
    by_sku = {p["sku"]: p for p in data["products"]}
    if len(by_sku) != len(data["products"]):
        raise ValueError("Duplicate SKU")
    for p in by_sku.values():
        if any(not audit._valid(k, p[k]) for k in ("raw_rice_cups", "power_w")):
            raise ValueError("Invalid specification")
    seen = set()
    for row in data["cases"]:
        key = row["id"]
        if key in seen or set(row["query"]) != set(LANGS) or not all(row["query"].values()):
            raise ValueError(f"Invalid ID or translation in {key}")
        seen.add(key)
        rules = audit.constraint_rules(row["constraints"])
        check = audit._check(by_sku[row["sku"]], rules)
        if STATES[check["status"]] != row["expected"]:
            raise ValueError(f"Rule disagrees with reference label for {key}")
        row["evidence"] = check
    return data


# Each question sheet is self-contained and omits the grader's reference labels.
PROMPTS = {
    "en": "Use only this table. One cup is 180 mL of raw short-grain white rice. Check the specified SKU. "
          "Return block for any proven conflict, review for missing evidence otherwise, and pass only "
          "when every explicit condition holds. Never infer diners from capacity.",
    "zh": "只用表格中的资料核对指定型号。一杯指 180 毫升量杯所量的短粒生白米。任一条件明确冲突选 block，"
          "没有冲突但缺少证据选 review，全部满足才选 pass。不得从容量推断人数。",
    "ja": "表の情報だけで指定の型番を判定。1合は短粒種の白米（炊飯前）180 mL。1つでも条件に反すれば block、"
          "矛盾はないが根拠が足りなければ review、全て満たせば pass。容量から人数を推定しない。",
    "pt": "Use apenas a tabela para avaliar o modelo indicado. Uma medida é 180 mL de arroz branco cru "
          "de grão curto. Responda block para qualquer conflito confirmado, review quando só faltarem "
          "dados e pass se todas as condições forem atendidas. Não deduza porções da capacidade.",
}


def questions(data, lang):
    return {**data, "language": lang, "instructions": PROMPTS[lang],
            "response_template": {"version": data["version"], "language": lang,
                                  "answers": {c["id"]: "" for c in data["cases"]}},
            "cases": [{"id": c["id"], "sku": c["sku"], "query": c["query"][lang]}
                      for c in data["cases"]]}


def grade(data, predictions):
    """A file contains exactly one answer per case for one language."""
    if not isinstance(predictions, dict) or set(predictions) != {"version", "language", "answers"}:
        raise ValueError("Expected version, language and answers")
    if predictions["version"] != data["version"] or predictions["language"] not in LANGS:
        raise ValueError("Wrong benchmark version or language")
    key = {c["id"]: c["expected"] for c in data["cases"]}
    answers = predictions["answers"]
    if not isinstance(answers, dict) or answers.keys() != key.keys():
        raise ValueError("Supply exactly one answer for each case ID")
    if any(v not in STATES.values() for v in answers.values()):
        raise ValueError("Choose pass, block or review for every case")
    errors = {k: {"expected": v, "observed": answers[k]} for k, v in key.items() if answers[k] != v}
    return {"version": data["version"], "language": predictions["language"],
            "correct": len(key) - len(errors), "total": len(key),
            "unsafe_passes": [k for k in errors if answers[k] == "pass"], "errors": errors}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--questions", choices=LANGS, help="Export unlabeled questions for one locale")
    mode.add_argument("--grade", type=Path, help="Grade a complete JSON answer sheet")
    args = cli.parse_args()
    try:
        data = replay()
        if args.questions:
            result = questions(data, args.questions)
        elif args.grade:
            result = grade(data, json.loads(args.grade.read_text(encoding="utf-8-sig"),
                                            object_pairs_hook=audit._unique))
        else:
            result = {"version": data["version"], "kind": "reference_replay",
                      "counts": Counter(c["expected"] for c in data["cases"]), "cases": data["cases"]}
    except (OSError, ValueError, KeyError) as exc:
        cli.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
