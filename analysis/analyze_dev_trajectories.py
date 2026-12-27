"""Analyze all 29 PLE baseline dev-task trajectories joined with manifest.json rewards.

Produces analysis/dev_trajectory_summary.json with per-task ground-truth reward,
step counts, deliverable presence, tool-error classifications, and token metrics,
plus step-bracket Pareto plateau statistics.
"""

from __future__ import annotations

import collections
import json
import os
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "artifacts"
MANIFEST_PATH = ARTIFACTS / "manifest.json"
OUT = pathlib.Path(__file__).resolve().parent / "dev_trajectory_summary.json"
PARETO_OUT = pathlib.Path(__file__).resolve().parent / "dev_pareto_stats.json"


def main() -> None:
  manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
  manifest_tasks = manifest.get("tasks", {})
  rows = []

  for task_dir in sorted(ARTIFACTS.iterdir()):
    if not task_dir.is_dir():
      continue
    traj_path = task_dir / "trajectory.json"
    if not traj_path.exists():
      continue

    data = json.loads(traj_path.read_text(encoding="utf-8"))
    steps = data.get("steps", [])
    fm = data.get("final_metrics", {})
    mt = manifest_tasks.get(task_dir.name, {})
    reward = mt.get("reward")

    fmsg_path = task_dir / "final_message.md"
    fmsg_bytes = fmsg_path.stat().st_size if fmsg_path.exists() else 0

    files_dir = task_dir / "files"
    has_files = files_dir.is_dir()
    n_files = 0
    total_bytes = 0
    if has_files:
      for r, _, fs in os.walk(files_dir):
        for fn in fs:
          n_files += 1
          total_bytes += (pathlib.Path(r) / fn).stat().st_size

    tool_counts: collections.Counter[str] = collections.Counter()
    nonzero_exit = 0
    read_err = 0
    py_tracebacks = 0
    write_err = 0
    timeouts = 0
    edit_err = 0

    for s in steps:
      for tc in s.get("tool_calls") or []:
        tool_counts[tc.get("function_name", "unknown")] += 1
      obs = s.get("observation") or {}
      for res in obs.get("results") or []:
        content = str(res.get("content", ""))
        low = content.lower()
        if "exit_code=" in content and not content.startswith("exit_code=0"):
          nonzero_exit += 1
        if content.startswith("error: could not read") or "no such file or directory" in low:
          read_err += 1
        if "Traceback (most recent call last)" in content:
          py_tracebacks += 1
        if content.startswith("error: could not write"):
          write_err += 1
        if "timed_out" in low or "timeout" in low[:160]:
          timeouts += 1
        if "could not find" in low and "edit" in low:
          edit_err += 1

    rows.append({
        "task": task_dir.name,
        "reward": round(float(reward), 6) if reward is not None else None,
        "ended": mt.get("ended", "unknown"),
        "steps": len(steps),
        "has_files": has_files,
        "n_files": n_files,
        "total_kb": round(total_bytes / 1024, 1),
        "fmsg_bytes": fmsg_bytes,
        "nonzero_exit": nonzero_exit,
        "read_err": read_err,
        "tracebacks": py_tracebacks,
        "write_err": write_err,
        "edit_err": edit_err,
        "timeouts": timeouts,
        "prompt_tokens": fm.get("total_prompt_tokens", 0),
        "completion_tokens": fm.get("total_completion_tokens", 0),
        "cached_tokens": fm.get("total_cached_tokens", 0),
        "tools": dict(tool_counts),
        "model_name": (data.get("agent") or {}).get("model_name", "unknown"),
    })

  n = len(rows)
  scored = [r["reward"] for r in rows if r["reward"] is not None]
  zero_reward_tasks = [r for r in rows if r["reward"] == 0.0]

  brackets = [
      ("<=60 steps", [r for r in rows if r["steps"] <= 60]),
      ("61-90 steps", [r for r in rows if 61 <= r["steps"] <= 90]),
      ("91-120 steps", [r for r in rows if 91 <= r["steps"] <= 120]),
      (">120 steps", [r for r in rows if r["steps"] > 120]),
  ]
  bracket_stats = []
  for label, subset in brackets:
    rews = [r["reward"] for r in subset if r["reward"] is not None]
    bracket_stats.append({
        "bracket": label,
        "count": len(subset),
        "mean_reward": round(statistics.mean(rews), 4) if rews else 0.0,
        "median_reward": round(statistics.median(rews), 4) if rews else 0.0,
        "zero_reward_count": sum(1 for v in rews if v == 0.0),
        "mean_steps": round(statistics.mean(r["steps"] for r in subset), 1) if subset else 0.0,
    })

  pareto_summary = {
      "n_tasks": n,
      "mean_reward": round(statistics.mean(scored), 4),
      "median_reward": round(statistics.median(scored), 4),
      "zero_reward_tasks": [r["task"] for r in zero_reward_tasks],
      "perfect_reward_tasks": [r["task"] for r in rows if r["reward"] == 1.0],
      "brackets": bracket_stats,
  }

  OUT.write_text(json.dumps(rows, indent=2), encoding="utf-8")
  PARETO_OUT.write_text(json.dumps(pareto_summary, indent=2), encoding="utf-8")

  print(f"Total tasks: {n} | Mean reward: {pareto_summary['mean_reward']:.4f} | Median: {pareto_summary['median_reward']:.4f}")
  print(f"Zero-reward tasks ({len(zero_reward_tasks)}): {pareto_summary['zero_reward_tasks']}")
  print(f"Perfect-reward tasks: {pareto_summary['perfect_reward_tasks']}")
  for b in bracket_stats:
    print(f"  {b['bracket']:14s}: n={b['count']:2d} mean_reward={b['mean_reward']:.4f} zero={b['zero_reward_count']} avg_steps={b['mean_steps']:.1f}")


if __name__ == "__main__":
  main()
