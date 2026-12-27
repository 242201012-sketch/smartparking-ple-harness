# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Pi coding agent harness (`@earendil-works/pi-coding-agent`).

Runs one headless Pi session per task. Pi runs in the serve container while the
task's files live in the task container. `task-tools.ts` replaces Pi's built-in
`read`, `write`, `edit`, and `bash` tools with versions that operate on the task
container through `taskbridge.Relay`, and the task's MCP servers are proxied
through the same relay. Pi's agent loop handles model calls, tool execution,
retries, and conversation compaction, returning its last response as the final
message.

The model is configured from the environment variables set by the evaluator in
`models.json` for each task. Claude and Gemini models use their native APIs
under Pi's built-in provider names (`anthropic` and `google`) so Pi's catalog
supplies their limits, thinking support, and image input capabilities. Any other
model uses the OpenAI-compatible `MODEL_BASE_URL` and `MODEL_API_KEY` under a
custom `model` provider with `UNKNOWN_MODEL` limits.
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
from typing import Any

import taskbridge

HERE = pathlib.Path(__file__).resolve().parent
# npm ci, from package-lock.json
PI = shutil.which("pi") or str(HERE / "node_modules" / ".bin" / "pi")
# pi's --thinking level: off, minimal, low, medium, high, xhigh or max
# Configurable via PLE_THINKING env var for controlled score-vs-cost sweeps.
THINKING = os.environ.get("PLE_THINKING", "high").strip().lower() or "high"
# stop pi this long before the deadline (less on short tasks) so its final
# summary and deliverable verification arrive cleanly
STOP_BEFORE_SEC = int(os.environ.get("PLE_STOP_BEFORE_SEC", "120"))
RECOVERY_MIN_REMAINING_SEC = 180
MAX_ERROR_STREAK_WARN = 4
CATALOG_TIMEOUT_SEC = 30
# Request features the Google Cloud route for Claude refuses. pi leaves them
# out, and the Anthropic API works without them too.
COMPAT = {
    "supportsStrictTools": False,
    "supportsMidConvoEffort": False,
    "supportsMidConvoSystemMessages": False,
    "supportsMidConvoToolChanges": False,
}
# A model pi's catalog does not know gets these limits; tune them for yours.
UNKNOWN_MODEL = {"input": ["text"], "contextWindow": 128000, "maxTokens": 16384}
NOTE = (
    "You are working on a physical-engineering task. Your tools act on the"
    " task's Linux container, whose working directory is {workdir}; it has no"
    " internet access. Follow this disciplined workflow:\n"
    "1. RECON FIRST: Read the full instruction, list {workdir} and any"
    " referenced folders before opening files (never guess paths), and record"
    " every exact deliverable path, filename, and required format.\n"
    "2. DELIVER EARLY: After initial inspection, create an initial valid"
    " deliverable draft at the exact requested path early in the session, then"
    " refine it iteratively so no task ever finishes with missing outputs.\n"
    "3. VERIFY QUANTITATIVELY: Run self-contained Python checks in the"
    " container to confirm units, signs, boundary conditions, calculations,"
    " schema/file integrity, and zero syntax/runtime errors before finalizing.\n"
    "4. LEAN CONTEXT: Avoid re-reading large generated scripts (>30 KB) in"
    " full; inspect only changed sections, diffs, or targeted line ranges.\n"
    "5. CLEAN SUMMARY: Before finishing, confirm every requested deliverable"
    " exists and is non-empty, then reply with a concise summary listing each"
    " output path and the verification checks passed."
)


def provider() -> tuple[str, dict[str, Any]]:
  """Returns the Pi provider name and its `models.json` entry.

  Returns:
    A tuple of `(provider_name, provider_config)`.
  """
  if os.environ.get("ANTHROPIC_BASE_URL"):
    return "anthropic", {
        "baseUrl": os.environ["ANTHROPIC_BASE_URL"],
        "api": "anthropic-messages",
        "apiKey": "$ANTHROPIC_API_KEY",
        "compat": COMPAT,
    }
  if os.environ.get("GOOGLE_GEMINI_BASE_URL"):
    return "google", {
        "baseUrl": os.environ["GOOGLE_GEMINI_BASE_URL"] + "/v1beta",
        "api": "google-generative-ai",
        "apiKey": "$GEMINI_API_KEY",
    }
  return "model", {
      "baseUrl": os.environ["MODEL_BASE_URL"],
      "api": "openai-completions",
      "apiKey": "$MODEL_API_KEY",
  }


def in_catalog(name: str, model: str, env: dict[str, str]) -> bool:
  """Checks whether Pi's built-in model catalog recognizes `model`.

  If the probe hangs beyond `CATALOG_TIMEOUT_SEC` or fails, returns `False` so
  the model is configured explicitly with `UNKNOWN_MODEL` limits.

  Args:
    name: Provider name (`anthropic`, `google`, or `model`).
    model: Model identifier string.
    env: Subprocess environment variables for the Pi CLI probe.

  Returns:
    `True` if `(name, model)` appears in `pi --list-models`, else `False`.
  """
  try:
    out = subprocess.run(
        [PI, "--offline", "--list-models", model],
        env=env,
        capture_output=True,
        text=True,
        timeout=CATALOG_TIMEOUT_SEC,
        check=False,
    ).stdout
  except (subprocess.TimeoutExpired, OSError):
    return False
  return any(line.split()[:2] == [name, model] for line in out.splitlines())


def configure(
    agent_dir: pathlib.Path,
    relay: taskbridge.Relay,
    session: taskbridge.Session,
    env: dict[str, str],
) -> tuple[str, str]:
  """Writes Pi's model, settings, and MCP configuration files for a task.

  Args:
    agent_dir: Directory where Pi reads its configuration files.
    relay: Local HTTP relay for the task container and its MCP servers.
    session: Active task session.
    env: Environment dictionary passed to Pi subprocesses.

  Returns:
    A tuple of `(provider_name, model_name)`.
  """
  model = os.environ["MODEL_NAME"]
  name, config = provider()
  models = agent_dir / "models.json"
  # `pi --list-models` reads the provider here
  models.write_text(json.dumps({"providers": {name: config}}))
  if not in_catalog(name, model, env):
    config["models"] = [{"id": model, "name": model, **UNKNOWN_MODEL}]
    models.write_text(json.dumps({"providers": {name: config}}))
  settings = {
      "defaultProjectTrust": "never",
      "quietStartup": True,
      "cacheWarming": "off",
      "retry": {"maxRetries": 6, "maxAgentDelayMs": 60000},
  }
  (agent_dir / "settings.json").write_text(json.dumps(settings))
  servers = {
      s["name"]: {"url": relay.mcp_url(s["name"]), "timeout": 300}
      for s in session.mcp_servers
  }
  (agent_dir / "mcp.json").write_text(json.dumps({"mcpServers": servers}))
  return name, model


class Run:
  """Tracks JSON stream events from a single Pi subprocess run."""

  def __init__(self, session: taskbridge.Session, model: str):
    self.session, self.model, self.replies = session, model, 0
    self.tool_calls = 0
    self.tool_errors = 0
    self.consecutive_errors = 0
    self.written_files: set[str] = set()

  def _record_possible_write(self, tool_name: str, args: Any) -> None:
    if not isinstance(args, dict):
      return
    name_low = (tool_name or "").lower()
    if name_low in ("write", "edit", "write_file"):
      path = args.get("path") or args.get("file_path")
      if isinstance(path, str) and path.strip():
        self.written_files.add(path.strip())
    elif name_low in ("bash", "exec"):
      cmd = str(args.get("command") or "")
      # Detect common file-producing shell/python operations in the task container
      if any(tok in cmd for tok in (">", ".save(", ".to_csv(", ".to_excel(", "write_text(", "open(", "savefig(", "docx", "xlsx", "pdf", "ifc")):
        self.written_files.add("<bash-artifact>")

  async def on_event(self, event: dict[str, Any]) -> None:
    """Processes a parsed JSON event from Pi, updating final message and usage.

    Args:
      event: Decoded JSON event dictionary from Pi's stdout stream.
    """
    kind, message = event.get("type"), event.get("message") or {}
    if kind == "message_end" and message.get("role") == "assistant":
      self.replies += 1
      text = "\n".join(
          b.get("text", "")
          for b in message.get("content") or []
          if b.get("type") == "text"
      )
      if text.strip():
        self.session.final_message = text.strip()
      if message.get("stopReason") == "error":
        await self.session.log(
            f"pi: model error: {message.get('errorMessage')}"
        )
      # input_tokens counts cached prompt tokens too
      u = message.get("usage") or {}
      await self.session.usage(
          self.model,
          input_tokens=u.get("input", 0)
          + u.get("cacheRead", 0)
          + u.get("cacheWrite", 0),
          output_tokens=u.get("output", 0),
          cache_read_tokens=u.get("cacheRead", 0),
      )
    elif kind == "tool_execution_start":
      self.tool_calls += 1
      tname = str(event.get("toolName") or "")
      targs = event.get("args")
      self._record_possible_write(tname, targs)
      await self.session.log(
          f"pi: {tname} {json.dumps(targs)[:300]}"
      )
    elif kind == "tool_execution_end":
      if event.get("isError"):
        self.tool_errors += 1
        self.consecutive_errors += 1
        await self.session.log(
            f"pi: tool_error #{self.tool_errors}"
            f" (streak={self.consecutive_errors}, tool={event.get('toolName')})"
        )
        if self.consecutive_errors == MAX_ERROR_STREAK_WARN:
          await self.session.log(
              "pi: [watchdog] consecutive tool-error streak detected;"
              " verify exact paths and schema before retrying"
          )
      else:
        self.consecutive_errors = 0
    elif kind in ("auto_retry_start", "compaction_start"):
      await self.session.log(f"pi: {kind} {json.dumps(event)[:300]}")

  async def on_line(self, line: bytes) -> None:
    """Parses a raw stdout line from Pi as JSON and forwards it to `on_event`.

    Args:
      line: Raw line bytes emitted by Pi.
    """
    try:
      event = json.loads(line)
    except ValueError:
      return
    if isinstance(event, dict):
      await self.on_event(event)


async def solve(session: taskbridge.Session) -> str:
  """Runs Pi on a single task and returns the final response.

  Creates an isolated temporary agent home, configures tools and MCP servers to
  communicate through `taskbridge.Relay`, and feeds the task instruction on
  standard input.

  Args:
    session: Active task session.

  Returns:
    The final message produced by Pi.

  Raises:
    RuntimeError: If Pi exits before the model produces any assistant reply.
  """
  with tempfile.TemporaryDirectory(
      prefix="pi-",
      dir=os.environ.get("HOME") or None,
      ignore_cleanup_errors=True,
  ) as scratch:
    agent_dir, work = (
        pathlib.Path(scratch) / "agent",
        pathlib.Path(scratch) / "work",
    )
    agent_dir.mkdir()
    work.mkdir()
    async with taskbridge.Relay(session) as relay:
      env = relay.env()
      env.update(
          PI_CODING_AGENT_DIR=str(agent_dir),
          PI_OFFLINE="1",
          PI_SKIP_VERSION_CHECK="1",
          PI_TELEMETRY="0",
          NODE_NO_WARNINGS="1",
          TASK_WORKDIR=session.workdir,
      )
      name, model = await asyncio.to_thread(
          configure, agent_dir, relay, session, env
      )
      argv = [
          PI,
          "--print",
          "--mode",
          "json",
          "--no-session",
          "-nc",
          "-ns",
          "-np",
          "-na",
          "-e",
          str(HERE / "task-tools.ts"),
          "--provider",
          name,
          "--model",
          model,
          "--thinking",
          THINKING,
          "--append-system-prompt",
          NOTE.format(workdir=session.workdir),
      ]
      run = Run(session, model)
      done = await taskbridge.run_process(
          argv,
          session,
          env=env,
          cwd=str(work),
          on_line=run.on_line,
          stdin=session.instruction.encode(),
          stop_before_sec=STOP_BEFORE_SEC,
          log_prefix="pi: ",
      )
      # Zero-deliverable watchdog: if the agent exited cleanly without writing
      # any artifact and ample task budget remains, execute one concise
      # recovery pass to materialize and verify the requested output files.
      remaining = getattr(session, "remaining_sec", lambda: 0.0)()
      if (
          done.code == 0
          and not run.written_files
          and remaining >= RECOVERY_MIN_REMAINING_SEC
      ):
        await session.log(
            "pi: [watchdog] zero deliverables detected after primary pass;"
            f" launching recovery pass ({remaining:.0f}s remaining)"
        )
        recovery_prompt = (
            "ZERO-DELIVERABLE WATCHDOG ALERT: Your previous pass completed"
            " without writing any output files to disk. Immediately review the"
            " task requirements below, write every required deliverable to its"
            " exact requested path, run a quick Python check confirming the"
            " files are non-empty and numerically valid, and return a concise"
            " summary.\n\nORIGINAL TASK:\n"
            + session.instruction
        )
        done = await taskbridge.run_process(
            argv,
            session,
            env=env,
            cwd=str(work),
            on_line=run.on_line,
            stdin=recovery_prompt.encode(),
            stop_before_sec=STOP_BEFORE_SEC,
            log_prefix="pi-recovery: ",
        )
      await session.log(
          f"pi: summary replies={run.replies} tool_calls={run.tool_calls}"
          f" tool_errors={run.tool_errors}"
          f" written_artifacts={len(run.written_files)}"
      )
  if not run.replies:
    raise RuntimeError(
        f"pi exited with {done.code} before the model answered:"
        f" {done.stderr[-2000:]}"
    )
  return session.final_message or "(pi stopped without a final message)"
