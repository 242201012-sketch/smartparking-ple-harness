"""Analyze all 29 PLE baseline dev-task trajectories in artifacts/.

Produces analysis/dev_trajectory_summary.json with per-task step counts,
deliverable presence, tool-error classifications, and token metrics.
"""

from __future__ import annotations

import collections
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "artifacts"
OUT = pathlib.Path(__file__).resolve().parent / "dev_trajectory_summary.json"


def main() -> None:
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
  print(f"Total tasks: {n}")
  print(f"Missing deliverables (no files/): {sum(1 for r in rows if not r['has_files'])}")
  print(f"Tasks with nonzero_exit>0: {sum(1 for r in rows if r['nonzero_exit'] > 0)} (total {sum(r['nonzero_exit'] for r in rows)})")
  print(f"Tasks with read_err>0: {sum(1 for r in rows if r['read_err'] > 0)} (total {sum(r['read_err'] for r in rows)})")
  print(f"Tasks with py_tracebacks>0: {sum(1 for r in rows if r['tracebacks'] > 0)} (total {sum(r['tracebacks'] for r in rows)})")
  print(f"Tasks with write_err>0: {sum(1 for r in rows if r['write_err'] > 0)} (total {sum(r['write_err'] for r in rows)})")
  print(f"Tasks with timeouts>0: {sum(1 for r in rows if r['timeouts'] > 0)} (total {sum(r['timeouts'] for r in rows)})")
  print(f"Total steps: {sum(r['steps'] for r in rows)}, Avg: {sum(r['steps'] for r in rows) / n:.1f}, Min: {min(r['steps'] for r in rows)}, Max: {max(r['steps'] for r in rows)}")
  tok_tasks = [r for r in rows if r["prompt_tokens"] > 0]
  print(f"Tasks with token metrics recorded: {len(tok_tasks)}/{n}")
  for r in tok_tasks:
    hit_rate = (r["cached_tokens"] / r["prompt_tokens"] * 100) if r["prompt_tokens"] else 0
    print(f"  {r['task']:32s} prompt={r['prompt_tokens']:,} cached={r['cached_tokens']:,} ({hit_rate:.1f}%) out={r['completion_tokens']:,}")

  print("\nTop 15 by anomalies / steps:")
  for r in sorted(
      rows,
      key=lambda x: (not x["has_files"], x["nonzero_exit"] + x["read_err"] + x["tracebacks"], x["steps"]),
      reverse=True,
  )[:15]:
    print(
        f"  {r['task']:35s} steps={r['steps']:3d} files={r['n_files']:2d}"
        f" ({r['total_kb']:7.1f}KB) exit!={r['nonzero_exit']:2d}"
        f" rdErr={r['read_err']:2d} tb={r['tracebacks']:2d} to={r['timeouts']:2d}"
    )

  OUT.write_text(json.dumps(rows, indent=2), encoding="utf-8")
  print(f"\nSaved: {OUT}")


if __name__ == "__main__":
  main()
