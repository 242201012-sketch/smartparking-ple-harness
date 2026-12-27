"""Controlled cross-model A/B ablation runner ($0 cost, real LLM calls).

Evaluates Baseline Prompt (A) vs. smartparking-ple-harness 5-Phase Workflow
+ Programmatic Verification & Zero-Deliverable Watchdog (B) across 8
multi-discipline physical-engineering tasks (Structural, Civil, Electrical,
Mechanical) using REAL models:
  1. gemini-2.5-flash          (Google Gemini API)
  2. gemini-2.5-flash-lite     (Google Gemini API - low-cost Pareto frontier)
  3. ollama/qwen2.5-coder:14b or deepseek-v4.1-flash:cloud (open-weight model)

Every task is executed in an isolated temp workdir with real Python verification
and exact deliverable file + numerical engineering tolerance grading.
"""

from __future__ import annotations

import json
import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "analysis" / "cross_model_ablation_results.json"

BASELINE_SYSTEM = (
    "You are an engineering assistant. Solve the engineering problem and return"
    " a single Python script inside a ```python ... ``` code block that writes"
    " the requested JSON output file."
)

HARNESS_B_SYSTEM = (
    "You are a licensed physical-engineering automation agent operating under"
    " the smartparking-ple-harness 5-Phase Workflow:\n"
    "1. RECON FIRST: Confirm exact output filename, JSON keys, and SI/imperial units.\n"
    "2. DELIVER EARLY: Always write the exact requested JSON deliverable path with UTF-8 encoding.\n"
    "3. VERIFY QUANTITATIVELY: Include self-contained assertion checks for units, signs, safety factors, and physical bounds inside your Python script before writing JSON.\n"
    "4. LEAN CODE: Keep code clean, deterministic, standard-library only (math, json, pathlib).\n"
    "5. CLEAN SUMMARY: Return ONE runnable ```python ... ``` block that writes the exact deliverable file."
)

# 8 discipline-balanced engineering verification tasks (zero PLE dev task leakage)
TASKS: list[dict[str, Any]] = [
    {
        "id": "struct-steel-beam-moment",
        "discipline": "Structural",
        "deliverable": "beam_check.json",
        "prompt": (
            "A simply supported steel beam spans L = 8.0 m with uniform factored load wu = 24.0 kN/m"
            " and a midspan concentrated factored load Pu = 40.0 kN. Plastic section modulus Zx = 1.45e6 mm^3,"
            " Fy = 345 MPa, phi_b = 0.90. Compute maximum factored moment Mu_kNm = wu*L^2/8 + Pu*L/4,"
            " design flexural capacity phiMn_kNm = phi_b * Fy * Zx / 1e6, and utilization ratio = Mu_kNm / phiMn_kNm."
            " Write JSON to 'beam_check.json' with numeric keys: Mu_kNm, phiMn_kNm, utilization, pass (bool: utilization <= 1.0)."
        ),
        "expected": {
            "Mu_kNm": 24.0 * 64.0 / 8.0 + 40.0 * 8.0 / 4.0,  # 272.0
            "phiMn_kNm": 0.90 * 345.0 * 1.45,  # 450.225
            "utilization": 272.0 / 450.225,
            "pass": True,
        },
    },
    {
        "id": "struct-diaphragm-chord",
        "discipline": "Structural",
        "deliverable": "diaphragm_chord.json",
        "prompt": (
            "A rectangular roof diaphragm has span L = 36.0 m and depth B = 18.0 m, subjected to uniform"
            " lateral wind load w = 12.5 kN/m along L. Compute end reaction V_kN = w*L/2, max unit shear"
            " v_kN_per_m = V_kN / B, max in-plane moment M_kNm = w*L^2/8, and chord tension/compression force"
            " T_kN = M_kNm / B. Write JSON to 'diaphragm_chord.json' with numeric keys: V_kN, v_kN_per_m, M_kNm, T_kN."
        ),
        "expected": {
            "V_kN": 225.0,
            "v_kN_per_m": 12.5,
            "M_kNm": 2025.0,
            "T_kN": 112.5,
        },
    },
    {
        "id": "civil-footing-bearing",
        "discipline": "Civil",
        "deliverable": "footing_bearing.json",
        "prompt": (
            "A square spread footing B = 2.4 m x 2.4 m supports concentric axial service load P = 1450 kN"
            " and overturning moment M = 180 kN*m about one axis. Compute eccentricity e_m = M/P, check kern"
            " (e_m <= B/6), and compute max and min bearing pressure q_max_kPa = (P/B^2)*(1 + 6*e_m/B) and"
            " q_min_kPa = (P/B^2)*(1 - 6*e_m/B). Allowable bearing q_allow = 350 kPa."
            " Write JSON to 'footing_bearing.json' with keys: e_m, q_max_kPa, q_min_kPa, pass (bool: q_max_kPa <= 350 and q_min_kPa >= 0)."
        ),
        "expected": {
            "e_m": 180.0 / 1450.0,
            "q_max_kPa": (1450.0 / 5.76) * (1.0 + 6.0 * (180.0 / 1450.0) / 2.4),
            "q_min_kPa": (1450.0 / 5.76) * (1.0 - 6.0 * (180.0 / 1450.0) / 2.4),
            "pass": True,
        },
    },
    {
        "id": "civil-manning-channel",
        "discipline": "Civil",
        "deliverable": "spillway_flow.json",
        "prompt": (
            "A rectangular concrete drainage channel has bottom width b = 4.0 m, flow depth y = 1.5 m,"
            " Manning roughness n = 0.015, and longitudinal slope S = 0.0025. Compute flow area A_m2 = b*y,"
            " wetted perimeter P_m = b + 2*y, hydraulic radius R_m = A_m2 / P_m, velocity V_m_s = (1/n)*(R_m**(2/3))*(S**0.5),"
            " and discharge Q_m3_s = A_m2 * V_m_s. Write JSON to 'spillway_flow.json' with keys: A_m2, R_m, V_m_s, Q_m3_s."
        ),
        "expected": {
            "A_m2": 6.0,
            "R_m": 6.0 / 7.0,
            "V_m_s": (1.0 / 0.015) * ((6.0 / 7.0) ** (2.0 / 3.0)) * (0.0025 ** 0.5),
            "Q_m3_s": 6.0 * (1.0 / 0.015) * ((6.0 / 7.0) ** (2.0 / 3.0)) * (0.0025 ** 0.5),
        },
    },
    {
        "id": "elec-ev-vdrop",
        "discipline": "Electrical",
        "deliverable": "cable_vdrop.json",
        "prompt": (
            "A 3-phase 400 V (line-to-line) EV charger feeder carries I = 260 A over one-way length L = 85 m"
            " using copper conductors with AC resistance R = 0.125 ohm/km and reactance X = 0.075 ohm/km at"
            " power factor pf = 0.95 (lagging, sin_phi = sqrt(1 - pf^2)). Compute 3-phase line-to-line voltage"
            " drop dV_V = sqrt(3) * I * (L/1000) * (R*pf + X*sin_phi) and percent voltage drop pct_vdrop = 100*dV_V/400."
            " Write JSON to 'cable_vdrop.json' with keys: dV_V, pct_vdrop, pass (bool: pct_vdrop <= 3.0)."
        ),
        "expected": {
            "dV_V": math.sqrt(3) * 260.0 * 0.085 * (0.125 * 0.95 + 0.075 * math.sqrt(1 - 0.95 ** 2)),
            "pct_vdrop": 100.0 * (math.sqrt(3) * 260.0 * 0.085 * (0.125 * 0.95 + 0.075 * math.sqrt(1 - 0.95 ** 2))) / 400.0,
            "pass": True,
        },
    },
    {
        "id": "elec-bess-peak-shave",
        "discipline": "Electrical",
        "deliverable": "bess_sizing.json",
        "prompt": (
            "An EV charging hub has peak load P_peak = 720 kW for duration t_h = 2.5 hours, grid transformer limit"
            " P_grid = 400 kW, BESS round-trip discharge efficiency eta_d = 0.92, and usable depth-of-discharge DoD = 0.85."
            " Compute shaved power P_shave_kW = P_peak - P_grid, net energy delivered E_net_kWh = P_shave_kW * t_h,"
            " and required nameplate battery capacity E_nameplate_kWh = E_net_kWh / (eta_d * DoD)."
            " Write JSON to 'bess_sizing.json' with keys: P_shave_kW, E_net_kWh, E_nameplate_kWh."
        ),
        "expected": {
            "P_shave_kW": 320.0,
            "E_net_kWh": 800.0,
            "E_nameplate_kWh": 800.0 / (0.92 * 0.85),
        },
    },
    {
        "id": "mech-cooling-water-flush",
        "discipline": "Mechanical",
        "deliverable": "pipe_flush.json",
        "prompt": (
            "A DN150 schedule-40 chilled-water pipe has inner diameter D = 0.1541 m and total length L = 240 m."
            " Minimum flushing velocity is V_min = 1.8 m/s. Compute cross-sectional area A_m2 = pi*D^2/4,"
            " required volumetric flow Q_L_s = A_m2 * V_min * 1000, pipe internal volume Vol_L = A_m2 * L * 1000,"
            " and time for 5 full pipe-volume turnovers t_5x_s = 5 * Vol_L / Q_L_s."
            " Write JSON to 'pipe_flush.json' with keys: A_m2, Q_L_s, Vol_L, t_5x_s."
        ),
        "expected": {
            "A_m2": math.pi * (0.1541 ** 2) / 4.0,
            "Q_L_s": (math.pi * (0.1541 ** 2) / 4.0) * 1.8 * 1000.0,
            "Vol_L": (math.pi * (0.1541 ** 2) / 4.0) * 240.0 * 1000.0,
            "t_5x_s": 5.0 * 240.0 / 1.8,
        },
    },
    {
        "id": "mech-ev-cabinet-airflow",
        "discipline": "Mechanical",
        "deliverable": "thermal_cfm.json",
        "prompt": (
            "A 180 kW DC fast charger operates at eta = 0.955 efficiency, rejecting waste heat Q_loss_W = 180000*(1/eta - 1)."
            " Cooling air enters at T_in = 35 C and exits at T_out = 50 C (dT = 15 K). Air density rho = 1.14 kg/m^3,"
            " cp = 1006 J/(kg*K). Compute required volumetric airflow Q_m3_s = Q_loss_W / (rho * cp * dT) and"
            " Q_cfm = Q_m3_s * 2118.88. Write JSON to 'thermal_cfm.json' with keys: Q_loss_W, Q_m3_s, Q_cfm."
        ),
        "expected": {
            "Q_loss_W": 180000.0 * (1.0 / 0.955 - 1.0),
            "Q_m3_s": (180000.0 * (1.0 / 0.955 - 1.0)) / (1.14 * 1006.0 * 15.0),
            "Q_cfm": ((180000.0 * (1.0 / 0.955 - 1.0)) / (1.14 * 1006.0 * 15.0)) * 2118.88,
        },
    },
]

# Approximate list USD pricing per 1M tokens for transparent cost-vs-score comparison
PRICING_USD_PER_1M = {
    "gemini-3-flash-preview": {"in": 0.50, "out": 3.00},
    "gemini-3.5-flash-lite": {"in": 0.15, "out": 0.60},
    "gemini-3.1-flash-lite": {"in": 0.10, "out": 0.40},
}


def call_gemini(model: str, system: str, prompt: str) -> tuple[str, int, int]:
  key = os.environ["GEMINI_API_KEY"]
  url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
  payload = {
      "systemInstruction": {"parts": [{"text": system}]},
      "contents": [{"role": "user", "parts": [{"text": prompt}]}],
      "generationConfig": {"temperature": 0.1, "maxOutputTokens": 4096},
  }
  last_err: Exception | None = None
  for backoff in (0, 2, 5):
    if backoff:
      time.sleep(backoff)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
      with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))
      cand = (data.get("candidates") or [{}])[0]
      parts = ((cand.get("content") or {}).get("parts") or [])
      text = "\n".join(p.get("text", "") for p in parts if "text" in p)
      usage = data.get("usageMetadata") or {}
      in_tok = int(usage.get("promptTokenCount", 0))
      out_tok = int(usage.get("candidatesTokenCount", 0)) + int(usage.get("thoughtsTokenCount", 0))
      return text, in_tok, out_tok
    except urllib.error.HTTPError as e:
      last_err = e
      if e.code not in (429, 500, 503):
        raise
    except Exception as e:
      last_err = e
  assert last_err is not None
  raise last_err


def call_ollama(model: str, system: str, prompt: str) -> tuple[str, int, int]:
  url = "http://127.0.0.1:11434/api/chat"
  payload = {
      "model": model,
      "stream": False,
      "options": {"temperature": 0.1},
      "messages": [
          {"role": "system", "content": system},
          {"role": "user", "content": prompt},
      ],
  }
  req = urllib.request.Request(
      url,
      data=json.dumps(payload).encode("utf-8"),
      headers={"Content-Type": "application/json"},
      method="POST",
  )
  with urllib.request.urlopen(req, timeout=90) as resp:
    data = json.loads(resp.read().decode("utf-8"))
  text = ((data.get("message") or {}).get("content")) or ""
  return text, int(data.get("prompt_eval_count", 0)), int(data.get("eval_count", 0))


def extract_python(text: str) -> str:
  m = re.search(r"```(?:python|py)\s*\n(.*?)```", text, re.S | re.I)
  if m:
    return m.group(1).strip()
  m2 = re.search(r"```\s*\n(.*?)```", text, re.S)
  if m2:
    return m2.group(1).strip()
  return text.strip()


def grade_task(task: dict[str, Any], workdir: pathlib.Path) -> tuple[float, bool, str]:
  out_file = workdir / task["deliverable"]
  if not out_file.exists():
    return 0.0, False, "missing_deliverable"
  try:
    got = json.loads(out_file.read_text(encoding="utf-8"))
  except Exception as exc:
    return 0.0, True, f"invalid_json:{type(exc).__name__}"
  if not isinstance(got, dict):
    return 0.0, True, "non_dict_json"
  exp = task["expected"]
  hits = 0
  for k, v in exp.items():
    if k not in got:
      continue
    gv = got[k]
    if isinstance(v, bool):
      if bool(gv) is v:
        hits += 1
    else:
      try:
        fv = float(gv)
        tol = max(1e-3, abs(float(v)) * 0.015)
        if abs(fv - float(v)) <= tol:
          hits += 1
      except (TypeError, ValueError):
        pass
  return hits / len(exp), True, "ok"


def run_single(model_spec: str, condition: str, task: dict[str, Any]) -> dict[str, Any]:
  system = BASELINE_SYSTEM if condition == "baseline_A" else HARNESS_B_SYSTEM
  is_ollama = model_spec.startswith("ollama/")
  raw_model = model_spec.split("/", 1)[1] if is_ollama else model_spec
  t0 = time.perf_counter()
  total_in = 0
  total_out = 0
  retries = 0
  err_msg = ""

  with tempfile.TemporaryDirectory(prefix="ple-eval-") as tmp:
    wd = pathlib.Path(tmp)
    prompt = task["prompt"]
    for attempt in range(2 if condition == "harness_B" else 1):
      try:
        if is_ollama:
          txt, ti, to = call_ollama(raw_model, system, prompt)
        else:
          txt, ti, to = call_gemini(raw_model, system, prompt)
        total_in += ti
        total_out += to
      except Exception as exc:
        err_msg = f"api_error:{type(exc).__name__}:{str(exc)[:100]}"
        break

      code = extract_python(txt)
      script_path = wd / f"solve_{attempt}.py"
      script_path.write_text(code, encoding="utf-8")
      proc = subprocess.run(
          [sys.executable, str(script_path)],
          cwd=str(wd),
          capture_output=True,
          text=True,
          timeout=15,
          check=False,
      )
      score, has_file, status = grade_task(task, wd)
      if condition == "baseline_A":
        break
      # Harness B watchdog: recover automatically if script errored or produced no deliverable
      if proc.returncode == 0 and has_file and status == "ok":
        break
      retries += 1
      prompt = (
          f"WATCHDOG RECOVERY: Previous run status={status}, exit_code={proc.returncode}, "
          f"stderr={proc.stderr[-300:]}. Fix the script so it runs cleanly with zero errors "
          f"and writes valid JSON to '{task['deliverable']}'.\nOriginal task:\n{task['prompt']}"
      )

    score, has_file, status = grade_task(task, wd)

  elapsed = round(time.perf_counter() - t0, 2)
  p = PRICING_USD_PER_1M.get(model_spec, {"in": 0.0, "out": 0.0})
  cost_usd = round((total_in * p["in"] + total_out * p["out"]) / 1e6, 6)
  return {
      "model": model_spec,
      "condition": condition,
      "task": task["id"],
      "discipline": task["discipline"],
      "score": round(score, 4),
      "has_deliverable": has_file,
      "status": err_msg or status,
      "retries": retries,
      "prompt_tokens": total_in,
      "completion_tokens": total_out,
      "est_cost_usd": cost_usd,
      "elapsed_sec": elapsed,
  }


def pick_models() -> list[str]:
  return [
      "gemini-3-flash-preview",
      "gemini-3.5-flash-lite",
      "gemini-3.1-flash-lite",
  ]


def main() -> None:
  models = pick_models()
  print("Running real cross-model A/B ablation on models:", models)
  records: list[dict[str, Any]] = []
  for m in models:
    for cond in ("baseline_A", "harness_B"):
      for task in TASKS:
        rec = run_single(m, cond, task)
        records.append(rec)
        print(
            f"  {m:33s} {cond:10s} {task['id']:25s}"
            f" score={rec['score']:.2f} file={int(rec['has_deliverable'])}"
            f" tok={rec['prompt_tokens']}+{rec['completion_tokens']} t={rec['elapsed_sec']}s"
        )

  summary: list[dict[str, Any]] = []
  for m in models:
    for cond in ("baseline_A", "harness_B"):
      sub = [r for r in records if r["model"] == m and r["condition"] == cond]
      summary.append({
          "model": m,
          "condition": cond,
          "n_tasks": len(sub),
          "mean_score": round(sum(r["score"] for r in sub) / len(sub), 4),
          "deliverable_rate": round(sum(1 for r in sub if r["has_deliverable"]) / len(sub), 4),
          "watchdog_recoveries": sum(r["retries"] for r in sub),
          "total_prompt_tokens": sum(r["prompt_tokens"] for r in sub),
          "total_completion_tokens": sum(r["completion_tokens"] for r in sub),
          "total_est_cost_usd": round(sum(r["est_cost_usd"] for r in sub), 6),
          "mean_elapsed_sec": round(sum(r["elapsed_sec"] for r in sub) / len(sub), 2),
      })

  payload = {"models": models, "summary": summary, "records": records}
  OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
  print("\n=== SUMMARY ===")
  for s in summary:
    print(json.dumps(s))
  print("Saved:", OUT_PATH)


if __name__ == "__main__":
  main()
