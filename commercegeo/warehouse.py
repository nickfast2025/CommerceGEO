"""Export an evaluated benchmark to a new SQLite database for local analysis."""

import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


_SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE runs (
    run_id INTEGER PRIMARY KEY, model TEXT NOT NULL, started TEXT NOT NULL,
    k INTEGER NOT NULL, data_hash TEXT NOT NULL
);
CREATE TABLE observations (
    observation_id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs,
    group_id TEXT NOT NULL, kind TEXT NOT NULL, display_order TEXT NOT NULL,
    variant TEXT NOT NULL, query TEXT NOT NULL, target TEXT NOT NULL,
    paired INTEGER NOT NULL, valid INTEGER NOT NULL, expected TEXT NOT NULL,
    action TEXT, rank INTEGER, hit INTEGER, action_ok INTEGER, passed INTEGER,
    claimed INTEGER, correct INTEGER, issues TEXT NOT NULL,
    UNIQUE (run_id, group_id, kind, display_order, variant)
);
CREATE TABLE recommendations (
    observation_id INTEGER NOT NULL REFERENCES observations, position INTEGER NOT NULL,
    sku TEXT NOT NULL, in_catalog INTEGER NOT NULL, eligible INTEGER,
    price INTEGER, stock INTEGER, ram_gb INTEGER, weight_g INTEGER, upgradeable INTEGER,
    PRIMARY KEY (observation_id, position)
);
CREATE VIEW paired_summary AS
SELECT run_id, variant, COUNT(*) AS paired_responses, SUM(passed) AS passed_responses,
       SUM(action_ok) AS correct_actions, SUM(claimed) AS facts_claimed,
       SUM(correct) AS facts_correct
FROM observations WHERE paired = 1 GROUP BY run_id, variant;
"""


def _write_report(db, report):
    db.executescript(_SCHEMA)
    groups = {group["id"]: group for group in report["dataset"]["groups"]}
    catalogs = {gid: {p["sku"]: p for p in group["products"]} for gid, group in groups.items()}
    for run_id, run in enumerate(report["runs"], 1):
        db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?)",
                   (run_id, run["model"], run["started"], report["k"], report["data_hash"]))
        for row in run["rows"]:
            gid = row["group"]
            for variant, result in row["versions"].items():
                valid = result["valid"]
                answer = result["answer"] if valid else {}
                observation = db.execute("""
                    INSERT INTO observations (
                        run_id, group_id, kind, display_order, variant, query, target,
                        paired, valid, expected, action, rank, hit, action_ok, passed,
                        claimed, correct, issues
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    run_id, gid, row["kind"], row["order"], variant, row["query"],
                    groups[gid]["target"], row["paired"], valid, row["expected"],
                    answer.get("action"), result.get("rank"), result.get("hit"),
                    result.get("action_ok"), not result["issues"] if valid else None,
                    result.get("claimed"), result.get("correct"),
                    json.dumps(result["issues"], ensure_ascii=False),
                ))
                for position, item in enumerate(answer.get("items", ()), 1):
                    sku = item["sku"]
                    product = catalogs[gid].get(sku, {})
                    db.execute("""
                        INSERT INTO recommendations (
                            observation_id, position, sku, in_catalog, eligible,
                            price, stock, ram_gb, weight_g, upgradeable
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        observation.lastrowid, position, sku, bool(product),
                        sku in row["qualified"] if product else None,
                        product.get("price"), product.get("stock"), product.get("ram_gb"),
                        product.get("weight_g"), product.get("upgradeable"),
                    ))


def export_sqlite(report, path):
    """Write a new database and return its path. Scoring errors are stored as a JSON list.

    Invalid responses have NULL score fields. Unknown SKUs have NULL catalog facts
    and eligibility. Each model run gets its own ID, even when names are identical.
    """
    path = Path(path)
    if os.path.lexists(path):
        raise FileExistsError(f"文件已存在：{path}")
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / "report.sqlite"
        with closing(sqlite3.connect(staged)) as db, db:
            _write_report(db, report)
        # Publishing the finished database is atomic and cannot replace another writer's file.
        os.link(staged, path)
    return path
