"""Build an offline demo from the captures and the E-GEO aggregate."""

import argparse
from copy import deepcopy
from html import escape
from string import Template
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commercegeo import __version__
from commercegeo.report import render, render_page
from commercegeo.runner import read_run, save
from commercegeo.scoring import evaluate
from scripts import basket_replay, seller_replay, share_kit
from skills.commercegeo.scripts import audit, intake, ricebench, workbook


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


def checker():
    """Self-contained page. Ship only the built-in cases and translated labels."""
    folder = ROOT / "site"
    html = (folder / "check.html").read_text(encoding="utf-8")
    copy = json.loads((folder / "check-i18n.json").read_text(encoding="utf-8"))
    for key, labels in copy.items():
        if set(labels) != set(ricebench.LANGS) or not all(labels.values()):
            raise ValueError(f"Missing translation for {key}")
    for marker, payload in [("__COPY__", copy), ("__RICE__", ricebench.replay())]:
        html = html.replace(marker, json.dumps(payload, ensure_ascii=False).replace("<", r"\u003c"))
    js = "\n".join((folder / name).read_text(encoding="utf-8") for name in ("offer-check.js", "check.js"))
    return html.replace("__SCRIPT__", js)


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
    baskets = json.loads(basket_replay.FIXTURE.read_text(encoding="utf-8"))
    data["baskets"] = [{**case, **result, "base": baskets["base"], "name": baskets["names"][case["sku"]]}
                       for case, result in zip(baskets["cases"], basket_replay.replay(baskets), strict=True)]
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
        "check.html": checker(),
        "report.html": render(main),
        "comparison.html": render(comparison),
        "pilot.html": render(pilot),
        "full.html": render(full),
    }
    return pages, results_svg(data["summary"])


def issue_seven():
    """The public share links have localized previews. The offline report ZIP stays self-contained."""
    site = ROOT / "site"
    template = Template((site / "issue7.html").read_text(encoding="utf-8"))
    translations = json.loads((site / "issue7.json").read_text(encoding="utf-8"))
    base = "https://nickfast2025.github.io/CommerceGEO/7/"
    issue = "https://github.com/nickfast2025/CommerceGEO/issues/7"
    files = {}
    for lang, name in (("en", "index.html"), ("zh", "zh.html"), ("pt", "pt.html")):
        image = f"price-{lang}.png"
        path = site / image
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing share card: {image}")
        files[image] = path.read_bytes()
        labels = {k: escape(v, quote=True) for k, v in translations[lang].items()}
        current = {key: ' aria-current="page"' if key == lang else '' for key in translations}
        page = template.substitute(**labels, **current, base=base, issue=issue, image=image,
                                   demo="zh" if lang == "zh" else "en",
                                   url=base if lang == "en" else base + name)
        files[name] = page.encode("utf-8")
    return files


def evidence_pages():
    """Publish only the two replay pages. Keep upstream PHP sources out of the build."""
    stock = json.loads((EXAMPLES / "offer-evidence" / "stock.json").read_text(encoding="utf-8"))
    pages = {}
    for name, data in (("seller.html", seller_replay.replay()), ("stock.html", stock)):
        path = ROOT / "site" / name
        if path.is_symlink():
            raise ValueError(f"Unexpected link: {path}")
        template = path.read_text(encoding="utf-8")
        if template.count("__LAB_DATA__") != 1:
            raise ValueError(f"Expected one data placeholder in {name}")
        encoded = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        pages[name] = template.replace("__LAB_DATA__", encoded).encode("utf-8")
    return pages


def build(out, refresh=False):
    pages, figure = assemble()
    outputs = {EXAMPLES / name: content for name, content in pages.items()}
    outputs[ROOT / "docs" / "results.svg"] = figure
    dataset = ricebench.replay()
    sheets = {EXAMPLES / "rice-questions" / f"{lang}.json":
              json.dumps(ricebench.questions(dataset, lang), ensure_ascii=False, indent=2) + "\n"
              for lang in ricebench.LANGS}
    outputs.update(sheets)
    for path, content in outputs.items():
        if refresh and (path in sheets or path.name in {"index.html", "check.html", "results.svg"}):
            save(path, content)
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            raise ValueError(f"Outdated example: {path.name}. Rebuild the reports and refresh the demo.")
    # Keep local captures and other files outside the Pages artifact.
    bundles = {"7": issue_seven(), "share": share_kit.build_kit(), "evidence": evidence_pages()}
    error = "Use a clean site directory. Unexpected files would be published."
    if out.is_symlink():
        raise ValueError(error)
    for entry in out.iterdir() if out.exists() else ():
        if entry.is_symlink():
            raise ValueError(error)
        if entry.name in pages and entry.is_file():
            continue
        if entry.name not in bundles or not entry.is_dir():
            raise ValueError(error)
        if any(p.is_symlink() or not p.is_file() or p.name not in bundles[entry.name]
               for p in entry.iterdir()):
            raise ValueError(error)
    for folder, files in bundles.items():
        (out / folder).mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (out / folder / name).write_bytes(content)
    for name, content in pages.items():
        save(out / name, content)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "_site")
    cli.add_argument("--refresh", action="store_true", help="Update the walkthrough, checker, question sheets and chart")
    options = cli.parse_args()
    build(options.out, options.refresh)
    print(f"Site ready at {options.out / 'index.html'}")
