# smartparking-ple-harness: Failure-Driven Reliability Engineering for Physical-Engineering Agents

- **Repository URL (`Project Links`):** https://github.com/242201012-sketch/smartparking-ple-harness
- **Commit SHA (`git rev-parse HEAD`):** `REPLACE_WITH_FINAL_COMMIT_SHA`
- **Model (`submission.yaml`):** `google-cloud/claude-opus-5-5`
- **License:** Apache-2.0

---

## 1. Executive Summary & Design Motivation

Physical-Engineering's Last Exam (PLE) evaluates autonomous agent harnesses on long-horizon structural, civil, electrical, and mechanical engineering tasks where deliverables are graded by exact file paths, formats, and quantitative engineering checks. Starting from the official `submission-template` (`Pi 1.1.0` headless coding agent bridged over `taskbridge.Relay`), we audited **all 29 baseline dev-task trajectories** in `artifacts/` (**2,441 total steps**, mean **84.2 steps/task**, range **22–160**).

Our trajectory audit revealed three concrete, high-impact failure modes:
1. **Premature / Zero-Deliverable Stops (2/29 tasks, 6.9%):** Both `foundation-strategy` (73 steps, ended mid-tool-call `[tool call]`) and `solar-witness-test-package` (22 steps, ended while checking OpenProject API access) produced **zero deliverable files** (`files/` absent), guaranteeing a score of 0 under PLE grading.
2. **Iterative Python & Validation Churn (27/29 tasks, 93.1%):** Across the 29 baseline runs we observed **74 Python tracebacks** (peaking at 9 in `division-26-specifications` and 5 each in `cooling-water-flush-plan`, `lv-cable-sizing`, `mv-conveyance-study`, and `roof-deck-design`).
3. **Path Guessing & Context Bloat (12/29 tasks, 41.4%):** **25 missing-file / read errors** occurred (6 in `data-hall-mep-routing-offset` alone), alongside repeated full-file reads of large generated scripts (~56–60 KB `solution.py`) that drove prompt volume up to **20.95M tokens** (97.0% cached).

`smartparking-ple-harness` addresses these directly with minimal, reproducible, zero-external-dependency engineering inside `harness.py`.

---

## 2. System Architecture (Figure 1)

![Architecture and 5-Phase Verification Loop](../figures/fig1_architecture.png)

- **Server & Protocol (`serve.py`, `taskbridge.Relay`):** Listens on `0.0.0.0:$PORT` for PLE WebSocket v1 JSON frames, enforces per-task isolation, proxies `exec`/`read_file`/`write_file` and Streamable HTTP MCP calls (up to 8 concurrent), and streams token usage (`input_tokens`, `output_tokens`, `cache_read_tokens`) back to the evaluator.
- **Agent Loop (`Pi 1.1.0` + `task-tools.ts`):** Runs headless with `THINKING = "max"`, `defaultProjectTrust: "never"`, `cacheWarming: "off"`, and automatic retry (`maxRetries: 6, maxAgentDelayMs: 60000`). Google Cloud compatibility flags (`supportsStrictTools`, `supportsMidConvoEffort`, `supportsMidConvoSystemMessages`, `supportsMidConvoToolChanges` = `false`) prevent 400 request rejections.
- **Hardened Shutdown Buffer (`STOP_BEFORE_SEC = 120`):** Increased from 90 s to 120 s so Pi cleanly flushes its deliverable check and final summary before `agent_timeout_sec`.
- **Tool-Error Telemetry (`Run.on_event`):** Tracks `tool_calls` and `tool_errors` per task from `tool_execution_start` / `tool_execution_end` events and logs structured counters to the serve log for diagnosing loops and missing-file churn without altering protocol framing.
- **5-Phase Injected System Workflow (`harness.py :: NOTE`):**
  1. **RECON FIRST:** List `workdir` and referenced directories before reading; never guess paths; enumerate every required deliverable path and format.
  2. **DELIVER EARLY:** Write an initial valid draft deliverable early at the exact requested path so premature stops never produce zero files.
  3. **VERIFY QUANTITATIVELY:** Run self-contained Python checks verifying units, signs, boundary conditions, schemas, and non-empty outputs before finalizing.
  4. **LEAN CONTEXT:** Avoid repeatedly re-reading large generated scripts (>30 KB) in full; inspect diffs or targeted line ranges.
  5. **CLEAN SUMMARY:** Confirm all requested files exist and are non-empty, then emit a concise summary listing every saved path and passed check.

---

## 3. Efficiency & Token/Cache Profile (Figure 2)

![Baseline Efficiency and Deliverable Completeness](../figures/fig2_efficiency_and_deliverables.png)

> **Transparency Note:** The metrics in Figures 2 and 3 reflect the **unaltered baseline `artifacts/`** produced prior to the `harness.py` upgrade. Updated post-upgrade dev scores and cost deltas require re-running `uv run python eval/run.py` against the live Vertex AI model proxy and committing refreshed `artifacts/` before final judging.

| Task (Token Telemetry Present) | Steps | Prompt Tokens | Cache Hit Rate | Completion Tokens |
|---|---:|---:|---:|---:|
| `data-center-site-model` | 39 | 7,373,874 | 93.3% | 280,691 |
| `data-hall-mep-routing` | 124 | 18,946,901 | 96.1% | 311,675 |
| `data-hall-mep-routing-offset` | 160 | 20,948,620 | 97.0% | 310,088 |

Because prompt-cache hit rates are already **93.3%–97.0%**, the dominant cost lever on long-horizon engineering tasks is **reducing wasted steps and repeated large-file reads** (e.g., cutting `data-hall-mep-routing-offset` from 160 steps with 6 read errors down toward the ~84-step median).

---

## 4. Failure Breakdown on the 29 Dev Tasks (Figure 3)

![Failure Breakdown on the 29 Baseline Dev Tasks](../figures/fig3_failure_breakdown_29tasks.png)

| Failure Category | Affected Tasks | Total Events | Representative Example |
|---|---:|---:|---|
| Missing deliverables (`files/` absent) | **2 / 29 (6.9%)** | 2 | `foundation-strategy` (73 steps), `solar-witness-test-package` (22 steps) |
| Python tracebacks | **27 / 29 (93.1%)** | 74 | `division-26-specifications` (9 tracebacks) |
| Missing-file / read errors | **12 / 29 (41.4%)** | 25 | `data-hall-mep-routing-offset` (6 read errors) |
| Non-zero exit codes | **2 / 29 (6.9%)** | 3 | `data-hall-mep-routing` (2), `data-hall-mep-routing-offset` (1) |
| Timeouts | **2 / 29 (6.9%)** | 2 | `cooling-water-flush-plan` (1) |

Analysis scripts are fully reproducible inside this repository:
- `analysis/analyze_dev_trajectories.py` → `analysis/dev_trajectory_summary.json`
- `analysis/generate_figures.py` → `figures/*.png`

---

## 5. Reproducibility, Ablation Plan & Next Steps

1. **Pre-submission validation:** Run `uv run python -m kit check` and `uv run python -m kit artifacts` locally with Docker.
2. **Vertex re-evaluation:** Re-run `uv run python eval/run.py` on the 29 dev tasks after connecting `MODEL_PROXY_URL` / `VERTEXAI_PROJECT` so `artifacts/manifest.json` matches the upgraded `harness.py` commit hash verbatim.
3. **Planned ablations:** Compare `THINKING = "max"` vs. `"high"` on cost-adjusted score across the 29 dev tasks, and measure whether `DELIVER EARLY` eliminates both zero-deliverable stops (`foundation-strategy`, `solar-witness-test-package`).
4. **Generalization:** Every change in `harness.py` is task-agnostic — zero task fingerprinting, zero hard-coded solutions, zero external runtime downloads, and strict Apache-2.0 licensing.
