"""Generate the 3 required Kaggle Writeup figures from real dev-set metrics.

Outputs:
  figures/fig1_architecture.png
  figures/fig2_efficiency_and_deliverables.png
  figures/fig3_failure_breakdown_29tasks.png
"""

from __future__ import annotations

import json
import pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUMMARY_PATH = ROOT / "analysis" / "dev_trajectory_summary.json"
FIG_DIR = ROOT / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

BG = "#0F172A"
CARD = "#1E293B"
BORDER = "#334155"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
BLUE = "#38BDF8"
GREEN = "#34D399"
AMBER = "#FBBF24"
RED = "#F87171"
PURPLE = "#A78BFA"


def fig1_architecture() -> None:
  fig, ax = plt.subplots(figsize=(13, 6.2), facecolor=BG)
  ax.set_facecolor(BG)
  ax.set_xlim(0, 100)
  ax.set_ylim(0, 52)
  ax.axis("off")

  ax.text(
      50, 48.2,
      "smartparking-ple-harness  —  Architecture & 5-Phase Verification Loop",
      ha="center", va="center", color=TEXT, fontsize=16, fontweight="bold",
  )
  ax.text(
      50, 45.0,
      "Model: google-cloud/claude-opus-5-5   |   Agent: Pi 1.1.0 (headless)   |   Protocol: PLE WebSocket v1   |   STOP_BEFORE_SEC = 120",
      ha="center", va="center", color=MUTED, fontsize=9.8,
  )

  def box(x, y, w, h, title, body, edge=BLUE, fc=CARD, title_color=BLUE):
    patch = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.2",
        facecolor=fc, edgecolor=edge, linewidth=1.8,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h - 2.3, title, ha="center", va="center",
            color=title_color, fontsize=10.5, fontweight="bold")
    ax.text(x + w / 2, y + (h - 3.6) / 2 + 0.5, body, ha="center", va="center",
            color=TEXT, fontsize=8.4, linespacing=1.42)

  # Top row: Evaluator -> serve.py -> Relay -> Pi -> Task Container
  box(2.5, 23, 16, 17, "PLE Evaluator", "WebSocket JSON v1\n(0.0.0.0:$PORT)\n• task instruction\n• limits / timeout\n• cancel signal", edge=PURPLE, title_color=PURPLE)
  box(22.5, 23, 17, 17, "serve.py & harness.py", "Session lifecycle\n• THINKING = max\n• tool_error telemetry\n• usage token stream\n• 120s drain buffer", edge=BLUE, title_color=BLUE)
  box(43.5, 23, 16, 17, "taskbridge.Relay", "Local HTTP proxy\n• exec / read / write\n• MCP streamable-http\n• base64 framing\n• up to 8 concurrent", edge=GREEN, title_color=GREEN)
  box(63.5, 23, 16, 17, "Pi 1.1.0 + task-tools", "Headless coding agent\n• read / write / edit\n• bash + MCP tools\n• auto-retry (6×)\n• compaction", edge=AMBER, title_color=AMBER)
  box(83.5, 23, 14, 17, "Task Container", "Isolated Linux\n• workdir: /app\n• no internet\n• Python / CAD / IFC\n• graded outputs", edge=RED, title_color=RED)

  for x1, x2 in [(19.2, 21.8), (40.2, 42.8), (60.2, 62.8), (80.2, 82.8)]:
    ax.annotate("", xy=(x2, 31.5), xytext=(x1, 31.5),
                arrowprops=dict(arrowstyle="<->", color=MUTED, lw=1.8))

  # Bottom strip: 5-Phase Engineering Workflow (NOTE prompt)
  strip = FancyBboxPatch(
      (2.5, 4.0), 95, 13.8, boxstyle="round,pad=0.6,rounding_size=1.2",
      facecolor="#132238", edgecolor=BLUE, linewidth=1.4, linestyle="--",
  )
  ax.add_patch(strip)
  ax.text(50, 15.6, "Injected System Workflow (harness.py :: NOTE) — Targets Baseline Failure Modes",
          ha="center", va="center", color=BLUE, fontsize=10, fontweight="bold")

  phases = [
      ("1. RECON FIRST", "List workdir & inspect\nall paths before reading\n(cuts 25 read errors)", BLUE),
      ("2. DELIVER EARLY", "Write initial valid draft\nto exact target path\n(fixes 2× zero-file stops)", RED),
      ("3. VERIFY QUANT.", "Run Python checks for\nunits, signs & schemas\n(cuts 74 tracebacks)", AMBER),
      ("4. LEAN CONTEXT", "Inspect diffs/slices,\nnot full >30 KB scripts\n(cuts token bloat)", PURPLE),
      ("5. CLEAN SUMMARY", "Confirm non-empty files\n& emit structured done\n(120s shutdown buffer)", GREEN),
  ]
  pw = 17.2
  gap = 1.6
  start_x = 4.2
  for i, (t, b, col) in enumerate(phases):
    px = start_x + i * (pw + gap)
    pbox = FancyBboxPatch(
        (px, 5.5), pw, 8.2, boxstyle="round,pad=0.35,rounding_size=0.9",
        facecolor=CARD, edgecolor=col, linewidth=1.3,
    )
    ax.add_patch(pbox)
    ax.text(px + pw / 2, 11.7, t, ha="center", va="center", color=col, fontsize=8.4, fontweight="bold")
    ax.text(px + pw / 2, 8.2, b, ha="center", va="center", color=TEXT, fontsize=7.6, linespacing=1.3)
    if i < len(phases) - 1:
      ax.annotate("", xy=(px + pw + gap - 0.15, 9.6), xytext=(px + pw + 0.15, 9.6),
                  arrowprops=dict(arrowstyle="->", color=MUTED, lw=1.4))

  out = FIG_DIR / "fig1_architecture.png"
  fig.tight_layout(pad=0.4)
  fig.savefig(out, dpi=180, facecolor=BG)
  plt.close(fig)
  print("Saved:", out)


def fig2_efficiency(rows: list[dict]) -> None:
  fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.6), facecolor=BG, gridspec_kw={"width_ratios": [1.35, 1]})
  for ax in (ax1, ax2):
    ax.set_facecolor(CARD)
    for sp in ax.spines.values():
      sp.set_color(BORDER)
    ax.tick_params(colors=MUTED, labelsize=8.8)

  # Left: Steps vs Deliverable size (KB) across all 29 baseline dev tasks
  ok = [r for r in rows if r["has_files"]]
  miss = [r for r in rows if not r["has_files"]]

  ax1.scatter(
      [r["steps"] for r in ok],
      [r["total_kb"] for r in ok],
      s=[65 + (r["tracebacks"] + r["read_err"]) * 22 for r in ok],
      c=BLUE, alpha=0.82, edgecolors=TEXT, linewidths=0.7,
      label="Delivered files/ (27/29)",
  )
  ax1.scatter(
      [r["steps"] for r in miss],
      [r["total_kb"] for r in miss],
      s=150, c=RED, marker="X", edgecolors=TEXT, linewidths=0.9,
      label="Missing files/ (2/29 — score 0 risk)", zorder=5,
  )
  for r in miss:
    ax1.annotate(
        r["task"], (r["steps"], r["total_kb"]),
        xytext=(8, 12 if r["steps"] > 50 else 22), textcoords="offset points",
        color=RED, fontsize=7.8, fontweight="bold",
        arrowprops=dict(arrowstyle="->", color=RED, lw=0.9),
    )
  top_steps = sorted(ok, key=lambda x: x["steps"], reverse=True)[:3]
  for r in top_steps:
    off = (-10, 12) if r["steps"] != 151 else (0, -18)
    ha = "right" if r["steps"] != 151 else "center"
    ax1.annotate(
        f"{r['task']} ({r['steps']})", (r["steps"], r["total_kb"]),
        xytext=off, textcoords="offset points", ha=ha,
        color=TEXT, fontsize=7.2,
    )

  ax1.set_title("Baseline Efficiency: Agent Steps vs. Deliverable Size (29 Dev Tasks)",
                color=TEXT, fontsize=11.2, fontweight="bold", pad=10)
  ax1.set_xlabel("Total Trajectory Steps (avg = 84.2, total = 2,441)", color=TEXT, fontsize=9.5)
  ax1.set_ylabel("Saved Deliverable Size (KB)", color=TEXT, fontsize=9.5)
  ax1.grid(color=BORDER, linestyle="--", alpha=0.45)
  ax1.legend(facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=8.4, loc="upper right")

  # Right: Token / Prompt-Cache Profile on the 3 tasks with recorded metrics
  tok_rows = [r for r in rows if r["prompt_tokens"] > 0]
  labels = [r["task"].replace("data-hall-", "dh-").replace("data-center-", "dc-") for r in tok_rows]
  cached_m = [r["cached_tokens"] / 1e6 for r in tok_rows]
  uncached_m = [(r["prompt_tokens"] - r["cached_tokens"]) / 1e6 for r in tok_rows]
  out_m = [r["completion_tokens"] / 1e6 for r in tok_rows]
  x = range(len(tok_rows))

  ax2.bar(x, cached_m, color=GREEN, width=0.52, label="Cached Prompt (M tok)")
  ax2.bar(x, uncached_m, bottom=cached_m, color=AMBER, width=0.52, label="Uncached Prompt (M tok)")
  ax2.bar(x, out_m, bottom=[c + u for c, u in zip(cached_m, uncached_m)], color=PURPLE, width=0.52, label="Completion (M tok)")

  for i, r in enumerate(tok_rows):
    total_m = (r["prompt_tokens"] + r["completion_tokens"]) / 1e6
    hit = r["cached_tokens"] / r["prompt_tokens"] * 100
    ax2.text(i, total_m + 0.5, f"{hit:.1f}%\ncached", ha="center", va="bottom",
             color=GREEN, fontsize=8.1, fontweight="bold")

  ax2.set_xticks(list(x))
  ax2.set_xticklabels(labels, color=TEXT, fontsize=8.5)
  ax2.set_ylim(0, max(c + u + o for c, u, o in zip(cached_m, uncached_m, out_m)) + 4.5)
  ax2.set_title("Recorded Token & Prompt-Cache Profile\n(3/29 Baseline Tasks with Token Telemetry)",
                color=TEXT, fontsize=10.8, fontweight="bold", pad=10)
  ax2.set_ylabel("Tokens (Millions)", color=TEXT, fontsize=9.5)
  ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.45)
  ax2.legend(facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=8.0, loc="upper left")

  fig.suptitle("Baseline Dev-Set Cost & Completeness Snapshot (Pending Post-Upgrade Vertex Re-Eval)",
               color=MUTED, fontsize=9.3, y=0.032)
  out = FIG_DIR / "fig2_efficiency_and_deliverables.png"
  fig.tight_layout(rect=[0, 0.06, 1, 1])
  fig.savefig(out, dpi=180, facecolor=BG)
  plt.close(fig)
  print("Saved:", out)


def fig3_failure_breakdown(rows: list[dict]) -> None:
  ranked = sorted(
      rows,
      key=lambda r: (
          1 if not r["has_files"] else 0,
          r["tracebacks"] + r["read_err"] + r["nonzero_exit"] + r["timeouts"],
          r["steps"],
      ),
  )
  # Show top 15 most error-dense tasks for crisp readability + summary annotation
  top = ranked[-15:]
  names = [r["task"] + ("  [NO FILES]" if not r["has_files"] else "") for r in top]
  tb = [r["tracebacks"] for r in top]
  rd = [r["read_err"] for r in top]
  ex = [r["nonzero_exit"] for r in top]
  to = [r["timeouts"] for r in top]

  fig, ax = plt.subplots(figsize=(12.2, 6.8), facecolor=BG)
  ax.set_facecolor(CARD)
  for sp in ax.spines.values():
    sp.set_color(BORDER)
  ax.tick_params(colors=MUTED, labelsize=8.6)

  y = range(len(top))
  ax.barh(y, tb, color=AMBER, height=0.68, label="Python Tracebacks (74 total across 27/29 tasks)")
  ax.barh(y, rd, left=tb, color=RED, height=0.68, label="Missing-File / Read Errors (25 total across 12/29)")
  left2 = [a + b for a, b in zip(tb, rd)]
  ax.barh(y, ex, left=left2, color=PURPLE, height=0.68, label="Non-Zero Exit Codes (3 total across 2/29)")
  left3 = [a + b for a, b in zip(left2, ex)]
  ax.barh(y, to, left=left3, color=BLUE, height=0.68, label="Timeouts (2 total across 2/29)")

  ax.set_yticks(list(y))
  ax.set_yticklabels(names, color=TEXT, fontsize=8.4)
  for i, r in enumerate(top):
    tot = r["tracebacks"] + r["read_err"] + r["nonzero_exit"] + r["timeouts"]
    col = RED if not r["has_files"] else TEXT
    ax.text(tot + 0.18, i, f"{tot}  ({r['steps']} steps)", va="center", color=col, fontsize=7.9, fontweight="bold" if not r["has_files"] else "normal")

  ax.set_xlim(0, max(a + b + c + d for a, b, c, d in zip(tb, rd, ex, to)) + 2.4)
  ax.set_title("Failure & Error Breakdown Across the 29 Baseline PLE Dev Tasks (Top 15 Tasks)",
               color=TEXT, fontsize=12.4, fontweight="bold", pad=12)
  ax.set_xlabel("Observed Tool / Runtime Anomalies in trajectory.json", color=TEXT, fontsize=9.8)
  ax.grid(axis="x", color=BORDER, linestyle="--", alpha=0.45)
  ax.legend(facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=8.4, loc="lower right")

  fig.text(
      0.5, 0.012,
      "2/29 baseline tasks produced ZERO deliverable files (foundation-strategy, solar-witness-test-package)  |  27/29 hit Python tracebacks  |  12/29 hit path/read errors",
      ha="center", color=RED, fontsize=8.7, fontweight="bold",
  )

  out = FIG_DIR / "fig3_failure_breakdown_29tasks.png"
  fig.tight_layout(rect=[0, 0.035, 1, 1])
  fig.savefig(out, dpi=180, facecolor=BG)
  plt.close(fig)
  print("Saved:", out)


def main() -> None:
  rows = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
  fig1_architecture()
  fig2_efficiency(rows)
  fig3_failure_breakdown(rows)


if __name__ == "__main__":
  main()
