"""Build an offline demo from the captures and the E-GEO aggregate."""

import argparse
from copy import deepcopy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commercegeo import __version__
from commercegeo.report import render, render_page
from commercegeo.runner import read_run, save
from commercegeo.scoring import evaluate
from skills.commercegeo.scripts import audit, intake, workbook


EXAMPLES = ROOT / "examples"
CASES = ("L03/conflict/forward", "L01/fit/forward", "L01/unclear/forward")
COLORS = ("#758ba0", "#a6b6c6", "#08786b")


def results_svg(stats):
    """Keep the README chart numerically identical to the published experiment."""
    measures = [
        ("Eligible target in top 3", "hits", "fit"),
        ("Ineligible target in top 3", "false_hits", "conflict"),
        ("Correct shopping decision", "action_ok", "total"),
    ]
    layers = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 418" width="1080" height="418" role="img" aria-labelledby="title desc">
  <title id="title">What changes when a seller adds a missing specification?</title>
  <desc id="desc">Qwen2.5 3B. Top-three placements for eligible and ineligible targets, plus the share of decisions that meet all constraints.</desc>
  <style>text{font:17px Arial,Helvetica,sans-serif;fill:#314a55}.bold{font-weight:bold;fill:#142f39}.count{font-size:16px;font-weight:bold}</style>
  <rect width="1080" height="418" rx="20" fill="#f3f7f7"/>
  <text class="bold" x="34" y="46" style="font-size:26px">One added spec, three outcomes</text>
  <text x="1044" y="44" text-anchor="end">Qwen2.5 3B  /  Chinese laptop queries</text>''']
    for i, label in enumerate(("Original", "Unchanged rerun", "Revised")):
        x = (36, 185, 416)[i]
        layers.append(f'  <rect x="{x}" y="74" width="14" height="14" rx="3" fill="{COLORS[i]}"/>')
        layers.append(f'  <text x="{x + 23}" y="87">{label}</text>')
    for i, (label, num, den) in enumerate(measures):
        top = 121 + 85 * i
        layers.append(f'  <text class="bold" x="36" y="{top + 34}">{label}</text>')
        for j, name in enumerate(("original", "repeat", "revised")):
            counts = stats[name]
            n, d = counts[num], counts[den]
            y = top + 22 * j
            width = 600 * n / d
            layers.extend([
                f'  <rect x="295" y="{y}" width="600" height="14" rx="3" fill="#e2e9ec"/>',
                f'  <rect x="295" y="{y}" width="{width:.2f}" height="14" rx="3" fill="{COLORS[j]}"/>',
                f'  <text class="count" x="1044" text-anchor="end" y="{y+13}">{n}/{d}  ({n/d:.1%})</text>',
            ])
    layers.append('  <text x="36" y="392">Each question contributes two display orders. Lower is better for ineligible placements.</text>')
    layers.append("</svg>")
    return "\n".join(layers) + "\n"


def demo_data(report):
    run = report["runs"][0]
    groups = {group["id"]: group for group in report["dataset"]["groups"]}
    paired = [row for row in run["rows"] if row["paired"]]
    explicit = [row["versions"]["revised"] for row in paired if row["kind"] != "unclear"]
    accurate = [v for v in explicit if v["claimed"] and v["claimed"] == v["correct"]]
    selected = {row["id"]: row for row in paired if row["id"] in CASES}
    cases = []
    for key in CASES:
        row = selected[key]
        group = groups[row["group"]]
        cases.append({
            "id": key, "query": row["query"], "target": group["target"],
            "addition": group["revised"].removeprefix(group["original"]),
            "versions": row["versions"], "qualified": row["qualified"],
        })
    return {
        "version": __version__, "cases": cases, "summary": run["summary"],
        "wrong": sum(not v["action_ok"] for v in accurate), "accurate": len(accurate),
        "questions": len(paired) // 2, "planned": run["planned"], "valid": run["valid"],
    }


def merchant_demo():
    """Score fictional edits to the workbook sample without inventing new AI answers."""
    fields = workbook.read_workbook(workbook.template())
    baseline, warnings = intake.parse_case(fields["requirements"], fields["products"], fields["answers"])
    if warnings:
        raise ValueError(f"Unexpected warnings in merchant demo: {warnings}")
    snapshots = {}
    for link in ("original", "fixed"):
        snapshots[link] = {}
        for evidence, people in (("unknown", None), ("fits", (1, 3)), ("outside", (3, 4))):
            case = deepcopy(baseline)
            products = {p["sku"]: p for p in case["products"]}
            first, second = case["answers"][0]["items"]
            if link == "fixed":
                first.update(landing_sku=first["sku"], landing_price=products[first["sku"]]["price"])
            if people:
                products[second["sku"]].update(min_people=people[0], max_people=people[1])
            report = audit.audit(case)
            result = report["results"][0]
            cards = result["cards"]
            snapshots[link][evidence] = {
                "verdict": result["verdict"],
                "destination": first["landing_sku"], "price": first["landing_price"],
                "people": people,
                "qualified": sum(card["sku"] in report["eligible"] for card in cards),
                "matched": sum(card["landing"]["matches"] for card in cards),
            }
    return snapshots


def offer_demo():
    """Keep the recommendation fixed and check each fictional landing page."""
    sample = ROOT / "skills" / "commercegeo" / "assets" / "offers.json"
    baseline = json.loads(sample.read_text(encoding="utf-8"))
    destinations = {}
    for page in [*baseline["offers"], {"price": 208}]:
        case = deepcopy(baseline)
        card = case["answers"][0]["items"][0]
        card["landing_price"] = page["price"]
        if "seller" in page:
            card["landing_seller"] = page["seller"]
        else:
            card.pop("landing_seller", None)
        result = audit.audit(case)["results"][0]
        link = result["cards"][0]["landing"]
        destinations[page.get("seller", "unknown")] = {
            "verdict": result["verdict"], "status": link["offer_status"],
            "quoted": link["quoted_price"], "price": link["observed_price"], "stock": link["offer_stock"],
        }
    return destinations


def assemble():
    first = EXAMPLES / "qwen25-3b.json"
    other = EXAMPLES / "qwen3-4b-L01.json"
    main = evaluate([read_run(first)])
    comparison = evaluate([read_run(path, ["L01"]) for path in (first, other)])
    pilot = evaluate([read_run(p, ["L01"]) for p in (
        EXAMPLES / "openai-L01.json", EXAMPLES / "deepseek-L01.json", first, other
    )])
    full = evaluate([read_run(p) for p in (
        EXAMPLES / "openai-full.json", EXAMPLES / "deepseek-full.json", first
    )])
    data = demo_data(main)
    data["merchant"] = merchant_demo()
    data["offers"] = offer_demo()
    data["full"] = {
        "k": full["k"], "data_hash": full["data_hash"],
        "excluded_questions": full["excluded_questions"],
        "runs": [{k: value for k, value in run.items() if k != "rows"} for run in full["runs"]],
    }
    data["pilot"] = [{
        "model": r["model"], "valid": r["valid"], "planned": r["planned"],
        "versions": {v: [s["clarified"], s["unclear"]] for v, s in r["summary"].items()},
    } for r in pilot["runs"]]
    joint = evaluate([read_run(first), read_run(EXAMPLES / "qwen25-3b-replication.json")])
    data["replication"] = [
        {key: {name: s[name] for name in ("hits", "fit", "false_hits", "conflict", "total")}
         for key, s in run["summary"].items() if key in {"original", "revised"}}
        for run in joint["runs"]
    ]
    external = json.loads((EXAMPLES / "external_rankings.json").read_text(encoding="utf-8"))
    data["external"] = {k: external[k] for k in ("common_queries", "top_k")}
    template = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    pages = {
        "index.html": render_page(template, data),
        "report.html": render(main),
        "comparison.html": render(comparison),
        "pilot.html": render(pilot),
        "full.html": render(full),
    }
    return pages, results_svg(data["summary"])


def build(out, refresh=False):
    pages, figure = assemble()
    outputs = {EXAMPLES / name: content for name, content in pages.items()}
    outputs[ROOT / "docs" / "results.svg"] = figure
    for path, content in outputs.items():
        if refresh and path.name in {"index.html", "results.svg"}:
            save(path, content)
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            raise ValueError(f"Outdated example: {path.name}. Rebuild the reports and refresh the demo.")
    # Keep local captures and other files outside the Pages artifact.
    if out.is_symlink() or (out.exists() and any(
        p.name not in pages or p.is_symlink() or not p.is_file() for p in out.iterdir()
    )):
        raise ValueError("Use a clean site directory. Unexpected files would be published.")
    for name, content in pages.items():
        save(out / name, content)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "_site")
    cli.add_argument("--refresh", action="store_true", help="Update examples/index.html and docs/results.svg")
    options = cli.parse_args()
    build(options.out, options.refresh)
    print(f"Site ready at {options.out / 'index.html'}")
