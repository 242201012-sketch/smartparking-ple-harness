"""Unit & protocol verification tests for smartparking-ple-harness."""

from __future__ import annotations

import asyncio
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import harness


class DummySession:
  def __init__(self, remaining: float = 600.0):
    self.workdir = "/app"
    self.instruction = "Compute load and save /app/result.json"
    self.final_message = ""
    self.logs: list[str] = []
    self.usages: list[dict] = []
    self._remaining = remaining

  def remaining_sec(self) -> float:
    return self._remaining

  async def log(self, text: str) -> None:
    self.logs.append(text)

  async def usage(self, model: str, **kwargs) -> None:
    self.usages.append({"model": model, **kwargs})


class TestSmartParkingPleHarness(unittest.TestCase):
  def test_submission_yaml_schema(self) -> None:
    text = (ROOT / "submission.yaml").read_text(encoding="utf-8")
    self.assertIn("name: smartparking-ple-harness", text)
    self.assertIn("model_api:", text)
    self.assertIn("serve:", text)
    self.assertLessEqual(len(text.encode("utf-8")), 16384)

  def test_provider_routing(self) -> None:
    saved = {k: os.environ.get(k) for k in ("ANTHROPIC_BASE_URL", "GOOGLE_GEMINI_BASE_URL", "MODEL_BASE_URL")}
    try:
      for k in saved:
        os.environ.pop(k, None)
      os.environ["ANTHROPIC_BASE_URL"] = "https://proxy.example/anthropic"
      name, cfg = harness.provider()
      self.assertEqual(name, "anthropic")
      self.assertEqual(cfg["api"], "anthropic-messages")

      os.environ.pop("ANTHROPIC_BASE_URL", None)
      os.environ["GOOGLE_GEMINI_BASE_URL"] = "https://proxy.example/gemini"
      name, cfg = harness.provider()
      self.assertEqual(name, "google")
      self.assertTrue(cfg["baseUrl"].endswith("/v1beta"))

      os.environ.pop("GOOGLE_GEMINI_BASE_URL", None)
      os.environ["MODEL_BASE_URL"] = "https://proxy.example/v1"
      name, cfg = harness.provider()
      self.assertEqual(name, "model")
      self.assertEqual(cfg["api"], "openai-completions")
    finally:
      for k, v in saved.items():
        if v is None:
          os.environ.pop(k, None)
        else:
          os.environ[k] = v

  def test_run_watchdog_tracks_writes_and_error_streaks(self) -> None:
    session = DummySession()
    run = harness.Run(session, "claude-opus-5-5")

    async def drive() -> None:
      await run.on_event({
          "type": "tool_execution_start",
          "toolName": "write",
          "args": {"path": "/app/out/report.docx"},
      })
      for _ in range(harness.MAX_ERROR_STREAK_WARN):
        await run.on_event({
            "type": "tool_execution_end",
            "toolName": "read",
            "isError": True,
        })
      await run.on_event({
          "type": "message_end",
          "message": {
              "role": "assistant",
              "content": [{"type": "text", "text": "Saved /app/out/report.docx"}],
              "usage": {"input": 100, "cacheRead": 900, "cacheWrite": 0, "output": 50},
          },
      })

    asyncio.run(drive())
    self.assertIn("/app/out/report.docx", run.written_files)
    self.assertEqual(run.tool_errors, harness.MAX_ERROR_STREAK_WARN)
    self.assertTrue(any("[watchdog]" in line for line in session.logs))
    self.assertEqual(session.usages[0]["input_tokens"], 1000)
    self.assertEqual(session.usages[0]["cache_read_tokens"], 900)


if __name__ == "__main__":
  unittest.main()
