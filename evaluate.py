#!/usr/bin/env python3
"""Aggregate LayoutEditor model-benchmark results.

Reads every results/<run>/results.json, drops technical failures, keeps the
latest valid attempt per model, profile and task, and writes a summary that
can be rebuilt after new runs finish.
"""

import argparse
import json
import os
import statistics
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from catalog import TASKS  # noqa: E402
from report import load_json, write_json  # noqa: E402


def load_config(path):
    if path and os.path.isfile(path):
        return load_json(path)
    return {}


def is_technical(reason, patterns):
    text = reason or ""
    return any(pattern in text for pattern in patterns)


def iter_runs(results_dir):
    if not os.path.isdir(results_dir):
        return
    for name in sorted(os.listdir(results_dir)):
        path = os.path.join(results_dir, name, "results.json")
        if not os.path.isfile(path):
            continue
        payload = load_json(path)
        yield name, payload


def collect(results_dir, config):
    patterns = list(config.get("technical_patterns") or [])
    catalog = {task["id"]: task for task in TASKS}
    attempts = []
    excluded = []
    for run, payload in iter_runs(results_dir):
        profile = payload.get("profile") or "console"
        started = payload.get("started") or run
        for row in payload.get("results") or []:
            item = {
                "run": run,
                "started": started,
                "profile": profile,
                "model": row.get("model"),
                "model_name": row.get("model_name"),
                "task": row.get("task"),
                "level": row.get("level") or (catalog.get(row.get("task")) or {}).get("level"),
                "ok": bool(row.get("ok")),
                "reason": row.get("reason") or "",
                "rounds": row.get("rounds"),
                "tool_calls": row.get("tool_calls"),
                "usage": row.get("usage") or {},
                "usd": row.get("usd"),
                "seconds": float(row.get("seconds") or 0),
            }
            if is_technical(item["reason"], patterns):
                item["excluded"] = True
                excluded.append(item)
            else:
                item["excluded"] = False
                attempts.append(item)
    latest = {}
    for item in attempts:
        key = (item["model"], item["profile"], item["task"])
        latest[key] = item
    return list(latest.values()), excluded


def token_total(usage):
    return int(usage.get("input") or 0) + int(usage.get("output") or 0)


def summarize_model(model, rows, catalog_n, labels):
    rows = sorted(rows, key=lambda item: (item.get("level") or 0, item.get("task") or ""))
    solved = sum(1 for row in rows if row["ok"])
    attempted = len(rows)
    measured = [
        row for row in rows
        if row.get("usd") is not None or token_total(row.get("usage") or {}) > 0
        or float(row.get("seconds") or 0) > 0
    ]
    seconds = [row["seconds"] for row in measured]
    usd_values = [row["usd"] for row in measured if row.get("usd") is not None]
    usd_known = len(usd_values) == len(measured) and measured
    usd = sum(usd_values) if usd_values else None
    tokens_in = sum(int((row.get("usage") or {}).get("input") or 0) for row in measured)
    tokens_out = sum(int((row.get("usage") or {}).get("output") or 0) for row in measured)
    tokens = tokens_in + tokens_out
    measured_n = len(measured)
    by_level = {}
    for level in range(1, 9):
        level_rows = [row for row in rows if row.get("level") == level]
        by_level[str(level)] = {
            "solved": sum(1 for row in level_rows if row["ok"]),
            "attempted": len(level_rows),
        }
    fails = [
        {"task": row["task"], "reason": row["reason"]}
        for row in rows if not row["ok"]
    ]
    return {
        "model": model,
        "label": labels.get(model) or model,
        "attempted": attempted,
        "solved": solved,
        "failed": attempted - solved,
        "solve_rate": (solved / attempted) if attempted else None,
        "coverage": (attempted / catalog_n) if catalog_n else None,
        "complete": attempted >= catalog_n,
        "usd": usd,
        "usd_known": usd_known,
        "usd_per_task": (usd / measured_n) if usd is not None and measured_n else None,
        "usd_per_solved": (usd / solved) if usd is not None and solved else None,
        "measured": measured_n,
        "seconds": sum(seconds),
        "seconds_mean": (sum(seconds) / measured_n) if measured_n else None,
        "seconds_median": statistics.median(seconds) if seconds else None,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens": tokens,
        "tokens_per_task": (tokens / measured_n) if measured_n and tokens else None,
        "tokens_known": tokens > 0,
        "levels": by_level,
        "fails": fails,
        "tasks": [
            {
                "task": row["task"],
                "level": row["level"],
                "ok": row["ok"],
                "usd": row["usd"],
                "seconds": row["seconds"],
                "tokens": token_total(row.get("usage") or {}),
                "run": row["run"],
                "profile": row.get("profile"),
            }
            for row in rows
        ],
    }


def combine_latest(latest, primary):
    chosen = {}
    for row in latest:
        key = (row["model"], row["task"])
        prev = chosen.get(key)
        if prev is None:
            chosen[key] = row
            continue
        if row["profile"] == primary and prev["profile"] != primary:
            chosen[key] = row
        elif row["profile"] == prev["profile"]:
            chosen[key] = row
    return list(chosen.values())


def build_summary(results_dir, config):
    catalog_n = int(config.get("catalog_tasks") or len(TASKS))
    labels = dict(config.get("labels") or {})
    primary = config.get("primary_profile") or "console"
    latest, excluded = collect(results_dir, config)
    by_profile = defaultdict(lambda: defaultdict(list))
    for row in latest:
        by_profile[row["profile"]][row["model"]].append(row)

    profiles = {}
    for profile, models in by_profile.items():
        summaries = [
            summarize_model(model, rows, catalog_n, labels)
            for model, rows in models.items()
        ]
        summaries.sort(key=lambda item: (
            -(item["solve_rate"] or 0),
            -(item["solved"]),
            item["model"],
        ))
        profiles[profile] = summaries

    combined_rows = combine_latest(latest, primary)
    combined_by_model = defaultdict(list)
    for row in combined_rows:
        combined_by_model[row["model"]].append(row)
    combined = [
        summarize_model(model, rows, catalog_n, labels)
        for model, rows in combined_by_model.items()
    ]
    combined.sort(key=lambda item: (
        -(item["solved"]),
        -(item["solve_rate"] or 0),
        item["model"],
    ))

    overlap = overlap_summary(combined, labels)

    excluded_by_model = defaultdict(int)
    for item in excluded:
        excluded_by_model[item["model"]] += 1

    return {
        "catalog_tasks": catalog_n,
        "primary_profile": primary,
        "notes": list(config.get("notes") or []),
        "excluded_technical": [
            {
                "run": item["run"],
                "model": item["model"],
                "task": item["task"],
                "reason": " ".join((item["reason"] or "").split())[:160],
            }
            for item in excluded
        ],
        "excluded_counts": dict(excluded_by_model),
        "profiles": profiles,
        "combined": combined,
        "overlap": overlap,
    }


def overlap_summary(models, labels, min_attempted=40):
    eligible = [item for item in models if item["attempted"] >= min_attempted]
    if len(eligible) < 2:
        return {"tasks": [], "models": []}
    common = None
    by_model = {}
    for item in eligible:
        tasks = {row["task"]: row for row in item["tasks"]}
        by_model[item["model"]] = tasks
        common = set(tasks) if common is None else (common & set(tasks))
    common = sorted(common or [])
    rows = []
    for item in eligible:
        picked = [by_model[item["model"]][task] for task in common]
        solved = sum(1 for row in picked if row["ok"])
        measured = [
            row for row in picked
            if row.get("usd") is not None or row.get("tokens") or float(row.get("seconds") or 0) > 0
        ]
        usd_values = [row["usd"] for row in measured if row.get("usd") is not None]
        usd = sum(usd_values) if usd_values else None
        seconds = [row["seconds"] for row in measured]
        tokens = sum(row["tokens"] for row in measured)
        rows.append({
            "model": item["model"],
            "label": labels.get(item["model"]) or item["model"],
            "attempted": len(picked),
            "solved": solved,
            "solve_rate": (solved / len(picked)) if picked else None,
            "usd": usd,
            "usd_per_task": (usd / len(measured)) if usd is not None and measured else None,
            "seconds_median": statistics.median(seconds) if seconds else None,
            "tokens_per_task": (tokens / len(measured)) if measured and tokens else None,
            "measured": len(measured),
        })
    rows.sort(key=lambda item: (-(item["solve_rate"] or 0), item["usd_per_task"] or 0))
    return {"min_attempted": min_attempted, "tasks": common, "models": rows}


def fmt_pct(value):
    if value is None:
        return "n/a"
    return "%.0f%%" % (100.0 * value)


def fmt_num(value, digits=2):
    if value is None:
        return "n/a"
    return ("%." + str(digits) + "f") % value


def write_report(path, summary):
    primary = summary["primary_profile"]
    models = summary.get("combined") or summary["profiles"].get(primary) or []
    lines = [
        "# LayoutEditor model evaluation",
        "",
        "Catalog: %d tasks. Console results take precedence; missing" % summary["catalog_tasks"],
        "tasks are filled from other profiles.",
        "New runs under `results/<timestamp>/` appear after",
        "`python3 evaluate.py` in this evaluation.",
        "",
    ]
    for note in summary.get("notes") or []:
        lines.append("- %s" % note)
    lines.extend(["", "## Models", ""])
    lines.append(
        "USD, runtime and tokens count only measured tasks. "
        "Grok 4.7 levels 1 to 6 from the grok-build-mcp run have no measurement."
    )
    lines.append("")
    lines.append(
        "| Model | Solved | Attempted | Rate | Measured | USD | USD/task | "
        "Median s | Tokens | Tokens/task |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for item in models:
        lines.append(
            "| %s | %d | %d/%d | %s | %d | %s | %s | %s | %s | %s |" % (
                item["label"], item["solved"], item["attempted"],
                summary["catalog_tasks"], fmt_pct(item["solve_rate"]),
                item.get("measured") or 0,
                fmt_num(item["usd"], 3), fmt_num(item["usd_per_task"], 3),
                fmt_num(item["seconds_median"], 1),
                item["tokens"] if item["tokens_known"] else "n/a",
                fmt_num(item["tokens_per_task"], 0),
            )
        )
    lines.extend(["", "## Levels", ""])
    header = "| Model | " + " | ".join("L%d" % level for level in range(1, 9)) + " |"
    lines.append(header)
    lines.append("| --- | " + " | ".join("---" for _ in range(8)) + " |")
    for item in models:
        cells = []
        for level in range(1, 9):
            cell = item["levels"][str(level)]
            if cell["attempted"] == 0:
                cells.append("—")
            else:
                cells.append("%d/%d" % (cell["solved"], cell["attempted"]))
        lines.append("| %s | %s |" % (item["label"], " | ".join(cells)))

    overlap = summary.get("overlap") or {}
    if overlap.get("models"):
        lines.extend(["", "## Shared tasks", ""])
        lines.append(
            "Intersection of models with at least %d attempts: %d tasks."
            % (overlap.get("min_attempted") or 0, len(overlap.get("tasks") or []))
        )
        lines.append("")
        lines.append(
            "Price, runtime and tokens only when every shared task "
            "was measured."
        )
        lines.append("")
        lines.append("| Model | Solved | Rate | Measured | USD/task | Median s | Tokens/task |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for item in overlap["models"]:
            complete = item.get("measured") == item.get("attempted")
            lines.append("| %s | %d/%d | %s | %d | %s | %s | %s |" % (
                item["label"], item["solved"], item["attempted"],
                fmt_pct(item["solve_rate"]), item.get("measured") or 0,
                fmt_num(item["usd_per_task"], 3) if complete else "n/a",
                fmt_num(item["seconds_median"], 1) if complete else "n/a",
                fmt_num(item["tokens_per_task"], 0) if complete else "n/a",
            ))

    other = {
        name: rows for name, rows in (summary.get("profiles") or {}).items()
        if name != primary
    }
    if other:
        lines.extend(["", "## Other profiles", ""])
        for name, rows in other.items():
            lines.append("### %s" % name)
            lines.append("")
            for item in rows:
                lines.append(
                    "- %s: %d/%d solved" % (item["label"], item["solved"], item["attempted"])
                )
            lines.append("")

    excluded = summary.get("excluded_technical") or []
    lines.extend(["", "## Excluded technical errors", ""])
    if not excluded:
        lines.append("None.")
    else:
        lines.append("| Run | Model | Task | Reason |")
        lines.append("| --- | --- | --- | --- |")
        for item in excluded:
            reason = (item.get("reason") or "").replace("|", "/")
            lines.append("| %s | %s | %s | %s |" % (
                item["run"], item["model"], item["task"], reason))
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path


def main():
    parser = argparse.ArgumentParser(description="Evaluate LayoutEditor model benchmark results")
    parser.add_argument("--results", default=os.path.join(HERE, "results"))
    parser.add_argument("--config", default=os.path.join(HERE, "evaluate.json"))
    parser.add_argument("--out", default=os.path.join(HERE, "results", "evaluation"))
    args = parser.parse_args()

    config = load_config(args.config)
    summary = build_summary(args.results, config)
    os.makedirs(args.out, exist_ok=True)
    write_json(os.path.join(args.out, "summary.json"), summary)
    report = write_report(os.path.join(args.out, "report.md"), summary)
    primary = summary.get("combined") or summary["profiles"].get(summary["primary_profile"]) or []
    print("wrote %s" % report)
    for item in primary:
        print("%s  %d/%d  %s  usd=%s  median_s=%s" % (
            item["model"], item["solved"], item["attempted"],
            fmt_pct(item["solve_rate"]),
            fmt_num(item["usd"], 3),
            fmt_num(item["seconds_median"], 1),
        ))
    print("excluded technical: %d" % len(summary.get("excluded_technical") or []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
