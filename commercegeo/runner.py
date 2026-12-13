"""Capture each turn independently and resume only compatible experiments."""

import json
import os
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, gateway
from .benchmark import digest, listings, select_groups, tasks, validate


def save(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(
        "w", dir=path.parent, suffix=".tmp", encoding="utf-8", newline="\n", delete=False
    )
    try:
        with tmp:
            tmp.write(text)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def read_run(path, groups=None):
    run = json.loads(Path(path).read_text(encoding="utf-8"))
    if run["schema"] != 1 or run["meta"]["data_hash"] != digest(run["data"]):
        raise ValueError(f"记录格式或题库校验失败 {path}")
    validate(run["data"])
    expected = {job[0] for job in tasks(run["data"])}
    if not isinstance(run["responses"], dict) or run["responses"].keys() - expected:
        raise ValueError("回答与题库不匹配")
    if groups:
        # Validate the original file before selecting a matched subset in memory.
        run["data"] = select_groups(run["data"], groups)
        run["meta"]["data_hash"] = digest(run["data"])
        run["responses"] = {
            key: entry for key, entry in run["responses"].items()
            if key.split("/", 1)[0] in groups
        }
    return run


@contextmanager
def _writer(path):
    """Lock a stable sidecar while the output file is replaced on every answer."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".capture-lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(f"无法锁定采集文件，请检查是否正在运行 {path}") from exc
        yield


def capture(data, path, *, model, base_url, api_key="", seed=42, timeout=60,
            retry_errors=False, only_groups=None):
    path = Path(path).resolve()
    with _writer(path):
        return _capture(data, path, model, base_url, api_key, seed, timeout, retry_errors, only_groups)


def _capture(data, path, model, base_url, api_key, seed, timeout, retry_errors, only_groups):
    gateway._endpoint(base_url)
    validate(data)
    if api_key and (api_key in model or api_key in json.dumps(data, ensure_ascii=False)):
        raise ValueError("A credential was found in the model name or catalog. Nothing was sent.")
    meta = {
        "engine": "model",
        "model": model,
        "seed": seed,
        "version": __version__,
        "data_hash": digest(data),
        "endpoint_hash": digest(base_url),
        "prompt_hash": digest(gateway._SYSTEM_PROMPT),
    }
    if path.exists():
        run = read_run(path)
        if run["meta"] != meta:
            raise ValueError("输出文件属于另一轮评测，请换一个路径或使用相同配置续跑")
    else:
        run = {
            "schema": 1, "meta": meta, "data": data, "responses": {},
            "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    answers = run["responses"]
    jobs = tasks(data, seed)
    if only_groups:
        # Keep the full manifest and seed so later requests can reuse the pilot.
        selected = {g["id"] for g in select_groups(data, only_groups)["groups"]}
        jobs = [job for job in jobs if job[1]["id"] in selected]
    failed = 0
    consecutive_errors = 0
    for i, (job_id, group, case, order, version) in enumerate(jobs, 1):
        previous = answers.get(job_id)
        if previous and (not retry_errors or "error" not in previous):
            continue
        cards = listings(group, order, version)
        start = time.monotonic()
        measurement = {}
        stop = False
        try:
            reply = gateway.ask(
                base_url=base_url, model=model, api_key=api_key,
                question=case["query"], products=cards, timeout=timeout, measurement=measurement,
            )
            entry = {"answer": reply}
            consecutive_errors = 0
        except RuntimeError as error:
            entry = {"error": str(error)}
            stop = isinstance(error, gateway.StopCapture)
            failed += 1
            consecutive_errors += 1
        if measurement:
            entry["measurement"] = measurement
        entry["elapsed_ms"] = round(1000 * (time.monotonic() - start))
        if previous:
            entry["previous_errors"] = [
                *previous.get("previous_errors", []), previous["error"]
            ]
        answers[job_id] = entry
        save(path, json.dumps(run, ensure_ascii=False, allow_nan=False))
        if i % 10 == 0 or i == len(jobs) or "error" in entry:
            print(f"{i}/{len(jobs)}  {job_id}  errors={failed}", flush=True)
        if stop:
            raise RuntimeError(f"Stopped and saved progress. {entry['error']}")
        if consecutive_errors >= 3:
            raise RuntimeError(f"连续三次请求失败，进度已保存。{entry['error']}")
    return run
