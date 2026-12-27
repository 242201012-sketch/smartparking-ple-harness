"""Generate all 4 Kaggle Writeup figures from real 29-task PLE dev metrics
and real live cross-model A/B ablation measurements ($0 Gemini API).

Outputs:
  figures/fig1_architecture.png
  figures/fig2_efficiency_and_deliverables.png
  figures/fig3_failure_breakdown_29tasks.png
  figures/fig4_cross_model_pareto.png
"""

from __future__ import annotations

import json
import pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUMMARY_PATH = ROOT / "analysis" / "dev_trajectory_summary.json"
PARETO_PATH = ROOT / "analysis" / "dev_pareto_stats.json"
ABLATION_PATH = ROOT / "analysis" / "cross_model_ablation_results.json"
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
  fig, ax = plt.subplots(figsize=(13.2, 6.4), facecolor=BG)
  ax.set_facecolor(BG)
  ax.set_xlim(0, 100)
  ax.set_ylim(0, 54)
  ax.axis("off")

  ax.text(
      50, 50.2,
      "smartparking-ple-harness  —  Architecture, Watchdog & 5-Phase Verification Loop",
      ha="center", va="center", color=TEXT, fontsize=15.5, fontweight="bold",
  )
  ax.text(
      50, 46.8,
      "Pi 1.1.0 (headless)  |  PLE WebSocket v1  |  PLE_THINKING=high  |  STOP_BEFORE_SEC=120  |  Zero-Deliverable Watchdog",
      ha="center", va="center", color=MUTED, fontsize=9.6,
  )

  def box(x, y, w, h, title, body, edge=BLUE, fc=CARD, title_color=BLUE):
    patch = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.2",
        facecolor=fc, edgecolor=edge, linewidth=1.8,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h - 2.3, title, ha="center", va="center",
            color=title_color, fontsize=10.2, fontweight="bold")
    ax.text(x + w / 2, y + (h - 3.6) / 2 + 0.5, body, ha="center", va="center",
            color=TEXT, fontsize=8.2, linespacing=1.42)

  box(2.5, 24, 16, 18, "PLE Evaluator", "WebSocket JSON v1\n(0.0.0.0:$PORT)\n• task instruction\n• limits / timeout\n• cancel signal", edge=PURPLE, title_color=PURPLE)
  box(22.5, 24, 17.5, 18, "serve.py & harness.py", "Session & Watchdog\n• PLE_THINKING=high\n• written_files tracker\n• 0-file recovery pass\n• error-streak guard\n• 120s drain buffer", edge=BLUE, title_color=BLUE)
  box(44.0, 24, 15.5, 18, "taskbridge.Relay", "Local HTTP proxy\n• exec / read / write\n• MCP streamable-http\n• base64 framing\n• up to 8 concurrent", edge=GREEN, title_color=GREEN)
  box(63.5, 24, 16, 18, "Pi 1.1.0 + task-tools", "Headless coding agent\n• read / write / edit\n• bash + MCP tools\n• auto-retry (6×)\n• compaction", edge=AMBER, title_color=AMBER)
  box(83.5, 24, 14, 18, "Task Container", "Isolated Linux\n• workdir: /app\n• no internet\n• Python / CAD / IFC\n• graded outputs", edge=RED, title_color=RED)

  for x1, x2 in [(19.2, 21.8), (40.7, 43.3), (60.2, 62.8), (80.2, 82.8)]:
    ax.annotate("", xy=(x2, 33.0), xytext=(x1, 33.0),
                arrowprops=dict(arrowstyle="<->", color=MUTED, lw=1.8))

  strip = FancyBboxPatch(
      (2.5, 4.0), 95, 14.5, boxstyle="round,pad=0.6,rounding_size=1.2",
      facecolor="#132238", edgecolor=BLUE, linewidth=1.4, linestyle="--",
  )
  ax.add_patch(strip)
  ax.text(50, 16.3, "Injected 5-Phase Engineering Workflow + Runtime Watchdog (harness.py)",
          ha="center", va="center", color=BLUE, fontsize=10, fontweight="bold")

  phases = [
      ("1. RECON FIRST", "List workdir & inspect\nall paths before reading\n(cuts 25 read errors)", BLUE),
      ("2. DELIVER EARLY", "Write initial valid draft\nto exact target path\n(+ 0-file watchdog)", RED),
      ("3. VERIFY QUANT.", "Run Python checks for\nunits, signs & schemas\n(cuts 74 tracebacks)", AMBER),
      ("4. LEAN CONTEXT", "Inspect diffs/slices,\nnot full >30 KB scripts\n(stops >120-step decay)", PURPLE),
      ("5. CLEAN SUMMARY", "Confirm non-empty files\n& emit structured done\n(120s shutdown buffer)", GREEN),
  ]
  pw = 17.2
  gap = 1.6
  start_x = 4.2
  for i, (t, b, col) in enumerate(phases):
    px = start_x + i * (pw + gap)
    pbox = FancyBboxPatch(
        (px, 5.5), pw, 8.6, boxstyle="round,pad=0.35,rounding_size=0.9",
        facecolor=CARD, edgecolor=col, linewidth=1.3,
    )
    ax.add_patch(pbox)
    ax.text(px + pw / 2, 12.1, t, ha="center", va="center", color=col, fontsize=8.4, fontweight="bold")
    ax.text(px + pw / 2, 8.3, b, ha="center", va="center", color=TEXT, fontsize=7.6, linespacing=1.3)
    if i < len(phases) - 1:
      ax.annotate("", xy=(px + pw + gap - 0.15, 9.8), xytext=(px + pw + 0.15, 9.8),
                  arrowprops=dict(arrowstyle="->", color=MUTED, lw=1.4))

  out = FIG_DIR / "fig1_architecture.png"
  fig.tight_layout(pad=0.4)
  fig.savefig(out, dpi=180, facecolor=BG)
  plt.close(fig)
  print("Saved:", out)


def fig2_efficiency(rows: list[dict], pareto: dict) -> None:
  fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.4, 5.8), facecolor=BG, gridspec_kw={"width_ratios": [1.25, 1]})
  for ax in (ax1, ax2):
    ax.set_facecolor(CARD)
    for sp in ax.spines.values():
      sp.set_color(BORDER)
    ax.tick_params(colors=MUTED, labelsize=8.8)

  # Left: Steps vs Deliverable size (KB) across all 29 PLE dev tasks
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
      label="Missing files/ (2/29 — score 0.0)", zorder=5,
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

  ax1.set_title("29 PLE Dev Tasks: Steps vs. Saved Deliverables",
                color=TEXT, fontsize=11.2, fontweight="bold", pad=10)
  ax1.set_xlabel("Total Trajectory Steps (mean = 84.2, total = 2,441)", color=TEXT, fontsize=9.5)
  ax1.set_ylabel("Saved Deliverable Size (KB)", color=TEXT, fontsize=9.5)
  ax1.grid(color=BORDER, linestyle="--", alpha=0.45)
  ax1.legend(facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=8.4, loc="upper right")

  # Right: Step-Bracket Reward Collapse across all 29 PLE dev tasks (real dev_pareto_stats.json!)
  brackets = pareto["brackets"]
  labels = [f"{b['bracket']}\n(n={b['count']})" for b in brackets]
  means = [b["mean_reward"] for b in brackets]
  medians = [b["median_reward"] for b in brackets]
  bar_colors = [BLUE, GREEN, AMBER, RED]
  x = range(len(brackets))

  bars = ax2.bar(x, means, color=bar_colors, width=0.52, alpha=0.9, label="Mean PLE Reward")
  ax2.plot(list(x), medians, color=TEXT, marker="o", lw=2.0, markersize=6, label="Median Reward")
  for i, b in enumerate(brackets):
    ax2.text(i, b["mean_reward"] + 0.028, f"{b['mean_reward']:.3f}", ha="center", va="bottom",
             color=bar_colors[i], fontsize=9.2, fontweight="bold")
  ax2.annotate(
      "-67.9% reward collapse\nabove 120 steps!",
      xy=(3, means[3] + 0.02), xytext=(1.75, 0.74),
      color=RED, fontsize=8.5, fontweight="bold",
      arrowprops=dict(arrowstyle="->", color=RED, lw=1.4),
  )

  ax2.set_xticks(list(x))
  ax2.set_xticklabels(labels, color=TEXT, fontsize=8.5)
  ax2.set_ylim(0, 0.88)
  ax2.set_title("Long-Horizon Degradation: Reward vs. Step Count\n(All 29 Dev Tasks, Overall Mean = 0.4912)",
                color=TEXT, fontsize=10.6, fontweight="bold", pad=10)
  ax2.set_ylabel("Graded PLE Reward (0.0 – 1.0)", color=TEXT, fontsize=9.5)
  ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.45)
  ax2.legend(facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=8.2, loc="upper right")

  fig.suptitle("Empirical Motivation for Lean Context & Watchdog Recovery on Long-Horizon Engineering Trajectories",
               color=MUTED, fontsize=9.2, y=0.025)
  out = FIG_DIR / "fig2_efficiency_and_deliverables.png"
  fig.tight_layout(rect=[0, 0.05, 1, 1])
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


def fig4_cross_model_pareto(ablation: dict) -> None:
  summary = ablation["summary"]
  fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.8), facecolor=BG)
  for ax in (ax1, ax2):
    ax.set_facecolor(CARD)
    for sp in ax.spines.values():
      sp.set_color(BORDER)
    ax.tick_params(colors=MUTED, labelsize=8.8)

  # Left panel: Score-vs-Cost Pareto Frontier (Log Cost/Task vs Mean Graded Score)
  colors = {
      "gemini-3-flash-preview": AMBER,
      "gemini-3.5-flash-lite": GREEN,
      "gemini-3.1-flash-lite": BLUE,
  }
  markers = {"baseline_A": "o", "harness_B": "D"}

  callouts = {
      ("gemini-3.1-flash-lite", "baseline_A"): (0.145, 108.0, "left"),
      ("gemini-3.5-flash-lite", "baseline_A"): (0.145, 84.5, "left"),
      ("gemini-3.1-flash-lite", "harness_B"):  (0.245, 71.0, "left"),
      ("gemini-3.5-flash-lite", "harness_B"):  (0.46, 108.0, "left"),
      ("gemini-3-flash-preview", "harness_B"): (6.2, 108.5, "center"),
      ("gemini-3-flash-preview", "baseline_A"): (6.5, 44.0, "right"),
  }
  for s in summary:
    m = s["model"]
    c = s["condition"]
    cost_milli = s["cost_per_task_usd"] * 1000.0
    score = s["mean_score"] * 100.0
    lbl = f"{m.replace('gemini-', 'G-')} ({'Base A' if c == 'baseline_A' else 'Harness B'})"
    ax1.scatter(
        cost_milli, score,
        s=155 if c == "harness_B" else 115,
        c=colors.get(m, PURPLE),
        marker=markers[c],
        edgecolors=TEXT, linewidths=1.0, zorder=5,
    )
    tx, ty, ha = callouts.get((m, c), (cost_milli, score + 6.0, "center"))
    ax1.annotate(
        f"{lbl}\n${cost_milli:.2f}/1k · {score:.0f}%",
        xy=(cost_milli, score), xytext=(tx, ty), ha=ha, va="center",
        color=colors.get(m, TEXT), fontsize=7.5, fontweight="bold" if c == "harness_B" else "normal",
        arrowprops=dict(arrowstyle="-", color=colors.get(m, MUTED), lw=0.9, alpha=0.8),
    )

  # Draw arrow showing Harness B improvement on gemini-3-flash-preview (Baseline A -> Harness B)
  g3_a = next(s for s in summary if s["model"] == "gemini-3-flash-preview" and s["condition"] == "baseline_A")
  g3_b = next(s for s in summary if s["model"] == "gemini-3-flash-preview" and s["condition"] == "harness_B")
  ax1.annotate(
      "",
      xy=(g3_b["cost_per_task_usd"] * 1000.0, g3_b["mean_score"] * 100.0),
      xytext=(g3_a["cost_per_task_usd"] * 1000.0, g3_a["mean_score"] * 100.0),
      arrowprops=dict(arrowstyle="->", color=GREEN, lw=2.2, ls="--"),
  )
  ax1.text(
      2.3, 76, "Harness B Lift:\n+50pp score\n-51.9% cost/task",
      color=GREEN, fontsize=8.3, fontweight="bold", ha="center",
      bbox=dict(boxstyle="round,pad=0.35", facecolor=BG, edgecolor=GREEN, lw=1.1),
  )

  ax1.set_xscale("log")
  ax1.set_xlim(0.12, 13.5)
  ax1.set_ylim(36, 117)
  ax1.set_title("Cross-Model Score-vs-Cost Pareto Frontier\n(Real Live API Runs Across 3 Gemini 3 Models)",
                color=TEXT, fontsize=10.8, fontweight="bold", pad=10)
  ax1.set_xlabel("Estimated API Cost per 1,000 Engineering Tasks (USD, log scale)", color=TEXT, fontsize=9.2)
  ax1.set_ylabel("Exact Numerical + Deliverable Score (%)", color=TEXT, fontsize=9.2)
  ax1.grid(True, which="both", color=BORDER, linestyle="--", alpha=0.4)

  # Right panel: Baseline A vs Harness B Side-by-Side Score & Cost/Task across all 3 models
  models = ["gemini-3-flash-preview", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
  short_names = ["Gemini 3 Flash\n(Reasoning)*", "Gemini 3.5\nFlash-Lite", "Gemini 3.1\nFlash-Lite"]
  a_scores = [next(s["mean_score"] * 100 for s in summary if s["model"] == m and s["condition"] == "baseline_A") for m in models]
  b_scores = [next(s["mean_score"] * 100 for s in summary if s["model"] == m and s["condition"] == "harness_B") for m in models]

  x = [0, 1, 2]
  w = 0.34
  ax2.bar([i - w / 2 for i in x], a_scores, width=w, color=RED, alpha=0.85, label="Baseline A (Plain Prompt)")
  ax2.bar([i + w / 2 for i in x], b_scores, width=w, color=GREEN, alpha=0.92, label="Harness B (5-Phase + Verify + Watchdog)")

  for i in x:
    ax2.text(i - w / 2, a_scores[i] + 2.2, f"{a_scores[i]:.0f}%", ha="center", color=RED, fontsize=9.0, fontweight="bold")
    ax2.text(i + w / 2, b_scores[i] + 2.2, f"{b_scores[i]:.0f}%", ha="center", color=GREEN, fontsize=9.0, fontweight="bold")

  ax2.set_xticks(x)
  ax2.set_xticklabels(short_names, color=TEXT, fontsize=8.8)
  ax2.set_ylim(0, 118)
  ax2.set_title("Controlled A/B Ablation: Baseline A vs. Harness B\n(8 Multi-Discipline Engineering Verification Tasks)",
                color=TEXT, fontsize=10.8, fontweight="bold", pad=10)
  ax2.set_ylabel("Deliverable & Quantitative Accuracy (%)", color=TEXT, fontsize=9.2)
  ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.45)
  ax2.legend(facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=8.2, loc="lower right")

  fig.suptitle("*Gemini 3 Flash Baseline A failed 4/8 tasks via unconstrained thinking-token truncation (4,092 tok); Harness B achieved 3/3 (100%) prior to AI Studio free-tier RPD cap.",
               color=MUTED, fontsize=8.4, y=0.022)
  out = FIG_DIR / "fig4_cross_model_pareto.png"
  fig.tight_layout(rect=[0, 0.05, 1, 1])
  fig.savefig(out, dpi=180, facecolor=BG)
  plt.close(fig)
  print("Saved:", out)


def main() -> None:
  rows = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
  pareto = json.loads(PARETO_PATH.read_text(encoding="utf-8"))
  ablation = json.loads(ABLATION_PATH.read_text(encoding="utf-8"))
  fig1_architecture()
  fig2_efficiency(rows, pareto)
  fig3_failure_breakdown(rows)
  fig4_cross_model_pareto(ablation)


if __name__ == "__main__":
  main()
