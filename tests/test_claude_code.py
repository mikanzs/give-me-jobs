"""The Claude Code AI option, exercised through `gmj` as a real program against a fake `claude` on PATH.

The fake records every call (arguments, stdin, the system prompt file, its working directory) and replies with
canned Claude Code JSON. The real Claude Code is never called from tests.
"""
import json
import os
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

from give_me_jobs.llm import UNTRUSTED_NOTE

ROOT = Path(__file__).resolve().parents[1]

FAKE_CLAUDE = r'''
import json, os, sys, time
from pathlib import Path

LOG, REPLIES = Path(sys.argv[1]), Path(sys.argv[2])
args = sys.argv[3:]
system = None
if "--system-prompt-file" in args:
    system = Path(args[args.index("--system-prompt-file") + 1]).read_text(encoding="utf-8")
elif "--system-prompt" in args:
    system = args[args.index("--system-prompt") + 1]
call = {"args": args, "stdin": sys.stdin.buffer.read().decode("utf-8"), "system": system,
        "cwd": os.getcwd(), "cwd_entries": os.listdir("."), "api_key_seen": "ANTHROPIC_API_KEY" in os.environ}
calls = LOG.read_text(encoding="utf-8").splitlines() if LOG.exists() else []
with LOG.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(call) + "\n")
canned = json.loads(REPLIES.read_text(encoding="utf-8"))
replies = canned["replies"]
reply = replies[min(len(calls) - canned["after"], len(replies) - 1)]
time.sleep(reply.get("sleep", 0))
sys.stdout.write(reply.get("stdout", ""))
sys.stderr.write(reply.get("stderr", ""))
sys.exit(reply.get("exit", 0))
'''


def result(text: str) -> dict:
    """What `claude -p --output-format json` prints when the call succeeds."""
    return {"stdout": json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text,
                                  "session_id": "fake", "num_turns": 1})}


USAGE_LIMIT = {"stdout": json.dumps({"type": "result", "subtype": "success", "is_error": True,
                                     "result": "Claude AI usage limit reached|1764000000"}), "exit": 1}
NOT_SIGNED_IN = {"stdout": json.dumps({"type": "result", "subtype": "success", "is_error": True,
                                       "result": "Invalid API key · Please run /login"}), "exit": 1}

HIGH_SCORE = json.dumps({"scores": {"pm_responsibilities": 24, "experience_seniority": 19, "technical_domain": 18,
                                    "ai_data_software": 14, "company_strategy": 9, "language_collaboration": 9},
                         "top_reasons": ["owns an AI agent platform"], "risks": [], "unmet_mandatory": [],
                         "remote_eligibility": "yes",
                         "eligibility_quote": "we hire across Latin America, including Brazil",
                         "relocation_or_office_required": False, "cover_letter_recommended": False})


class FakeClaude:
    """A fake `claude` executable first on PATH. `calls` lists what each invocation received."""

    def __init__(self, folder: Path, monkeypatch):
        folder.mkdir()
        self.log, self.replies_file = folder / "calls.jsonl", folder / "replies.json"
        script = folder / "fake_claude.py"
        script.write_text(FAKE_CLAUDE, encoding="utf-8")
        if os.name == "nt":
            (folder / "claude.cmd").write_text(
                f'@echo off\r\n"{sys.executable}" "{script}" "{self.log}" "{self.replies_file}" %*\r\n', encoding="utf-8")
        else:
            exe = folder / "claude"
            exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "{self.log}" "{self.replies_file}" "$@"\n')
            exe.chmod(0o755)
        monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
        self.reply(result("OK"))

    def reply(self, *replies: dict) -> None:
        """Canned replies for the next calls, one per call in order; the last one repeats."""
        self.replies_file.write_text(json.dumps({"after": len(self.calls), "replies": list(replies)}), encoding="utf-8")

    @property
    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []


@pytest.fixture()
def claude(workspace, tmp_path, monkeypatch):
    return FakeClaude(tmp_path / "fake-claude", monkeypatch)


def gmj(*args: str, stdin: str = "") -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-m", "give_me_jobs.cli", *args], input=stdin, capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=120)


def jobs_file(tmp_path, *picks: int) -> Path:
    data = json.loads((ROOT / "tests" / "fixtures" / "sample_jobs.json").read_text(encoding="utf-8"))
    chosen = [dict(data[i], published_at=(date.today() - timedelta(days=2)).isoformat()) for i in picks]
    path = tmp_path / "jobs.json"
    path.write_text(json.dumps(chosen), encoding="utf-8")
    return path


def test_scoring_goes_through_claude_code_with_every_tool_disabled(claude, tmp_path):
    claude.reply(result(HIGH_SCORE))
    run = gmj("discover", "--from-file", str(jobs_file(tmp_path, 0)))
    assert run.returncode == 0, run.stderr

    [call] = claude.calls
    args = call["args"]
    assert "-p" in args and args[args.index("--output-format") + 1] == "json"
    assert args[args.index("--tools") + 1] == ""                     # no built-in tools
    assert "--strict-mcp-config" in args and "--mcp-config" not in args  # no MCP tools either
    assert "--no-session-persistence" in args
    assert args[args.index("--model") + 1] == "sonnet"
    assert "Senior Product Manager, AI Platform" in call["stdin"]       # the prompt travels on stdin
    assert "Senior Product Manager, AI Platform" not in " ".join(args)
    assert UNTRUSTED_NOTE in call["system"]
    assert call["cwd_entries"] == [] and Path(call["cwd"]).resolve() != ROOT
    assert not Path(call["cwd"]).exists()                               # the neutral directory is thrown away

    listing = gmj("jobs", "--stage", "qualified")
    assert "93" in listing.stdout and "Acme AI" in listing.stdout      # the canned JSON was parsed into the score


def test_usage_limit_switches_the_rest_of_the_run_to_rules_based_scoring(claude, tmp_path):
    claude.reply(USAGE_LIMIT)
    run = gmj("run-daily", "--from-file", str(jobs_file(tmp_path, 0, 2, 5, 9)))
    assert run.returncode == 0, run.stderr

    assert len(claude.calls) == 1                                       # nothing more is asked of Claude Code
    report = Path(run.stdout.strip().splitlines()[-1].removeprefix("report: ")).read_text(encoding="utf-8")
    assert "usage limit reached" in report and "rules-based scoring" in report
    first = gmj("jobs", "--stage", "qualified,review,low_fit,prepared").stdout.split()[0]
    assert "(rules-based scoring)" in gmj("show", first).stdout


def failure(text: str) -> dict:
    """What `claude -p --output-format json` prints when the call fails."""
    return {"stdout": json.dumps({"type": "result", "subtype": "success", "is_error": True, "result": text}), "exit": 1}


FOUR_JOBS_FOR_THE_AI = (0, 2, 6, 9)  # eligible, and above the rules-based prefilter: each one is sent to the AI
HANG = dict(result(HIGH_SCORE), sleep=30)


def calls_to_score_four_jobs(claude, tmp_path) -> int:
    """Discover (and so score) the four jobs; how many Claude Code calls that took."""
    run = gmj("discover", "--from-file", str(jobs_file(tmp_path, *FOUR_JOBS_FOR_THE_AI)))
    assert run.returncode == 0, run.stderr
    return len(claude.calls)


def test_a_failure_that_only_mentions_a_rate_limit_or_oauth_keeps_claude_code_for_the_next_jobs(claude, tmp_path):
    claude.reply(failure("API Error: 429 rate_limit_error: too many concurrent requests, please retry"),
                 failure("API Error: 500 the oauth proxy reset the connection"), result(HIGH_SCORE))

    assert calls_to_score_four_jobs(claude, tmp_path) == 4  # every job was still offered to Claude Code


def test_timeouts_with_an_answer_in_between_keep_claude_code_on(claude, workspace, tmp_path):
    (workspace / "config" / "settings.local.yaml").write_text("llm:\n  claude_code:\n    timeout_s: 1\n", encoding="utf-8")
    claude.reply(HANG, result(HIGH_SCORE), HANG, result(HIGH_SCORE))

    assert calls_to_score_four_jobs(claude, tmp_path) == 4


def test_two_timeouts_in_a_row_switch_the_rest_of_the_run_to_rules_based_scoring(claude, workspace, tmp_path):
    (workspace / "config" / "settings.local.yaml").write_text("llm:\n  claude_code:\n    timeout_s: 1\n", encoding="utf-8")
    claude.reply(HANG)

    run = gmj("run-daily", "--from-file", str(jobs_file(tmp_path, *FOUR_JOBS_FOR_THE_AI)))
    assert run.returncode == 0, run.stderr

    assert len(claude.calls) == 2  # nothing more is asked of Claude Code
    report = Path(run.stdout.strip().splitlines()[-1].removeprefix("report: ")).read_text(encoding="utf-8")
    assert "AI unavailable" in report and "rules-based scoring" in report


def test_mock_interview_sends_the_whole_transcript_as_one_prompt(claude, tmp_path):
    claude.reply(result(HIGH_SCORE))
    gmj("discover", "--from-file", str(jobs_file(tmp_path, 0)))
    uid = gmj("jobs").stdout.split()[0]
    claude.reply(result("Tell me about a launch you led."), result("What would you change next time?"),
                 result("Feedback: clear structure."))

    run = gmj("interview", "mock", uid, "--rounds", "1", stdin="I shipped payouts over Pix in six weeks.\n\n")
    assert run.returncode == 0, run.stderr
    assert "What would you change next time?" in run.stdout and "Feedback: clear structure." in run.stdout

    second_question = claude.calls[2]
    transcript = second_question["stdin"]
    assert transcript.index("Tell me about a launch you led.") < transcript.index("I shipped payouts over Pix in six weeks.")
    assert second_question["args"][second_question["args"].index("--tools") + 1] == ""
    assert UNTRUSTED_NOTE in second_question["system"]


def ai_line(doctor_output: str) -> str:
    return next(line for line in doctor_output.splitlines() if line.strip().startswith("LLM (claude_code/"))


def test_doctor_confirms_claude_code_is_signed_in_with_one_tool_free_call(claude):
    run = gmj("doctor")
    assert run.returncode == 0, run.stderr
    assert "signed in" in ai_line(run.stdout) and "not signed in" not in ai_line(run.stdout)
    [call] = claude.calls
    assert call["args"][call["args"].index("--tools") + 1] == "" and "--no-session-persistence" in call["args"]


def test_doctor_says_when_claude_code_is_not_signed_in(claude):
    claude.reply(NOT_SIGNED_IN)
    line = ai_line(gmj("doctor").stdout)
    assert "not signed in" in line and "Please run /login" in line


def test_doctor_says_when_claude_code_is_not_installed(workspace):
    line = ai_line(gmj("doctor").stdout)
    assert "Claude Code not found" in line and "rules-based scoring only" in line


def test_models_come_from_preferences_as_claude_code_aliases(claude, workspace, tmp_path):
    (workspace / "config" / "settings.local.yaml").write_text("llm:\n  claude_code:\n    model: opus\n", encoding="utf-8")
    claude.reply(result(HIGH_SCORE))
    gmj("discover", "--from-file", str(jobs_file(tmp_path, 0)))
    [call] = claude.calls
    assert call["args"][call["args"].index("--model") + 1] == "opus"


def test_claude_code_uses_its_own_sign_in_not_an_api_key_from_the_environment(claude, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-for-the-anthropic-option-only")
    claude.reply(result(HIGH_SCORE))
    gmj("discover", "--from-file", str(jobs_file(tmp_path, 0)))
    [call] = claude.calls
    assert call["api_key_seen"] is False


def test_a_call_that_hangs_is_stopped_at_the_timeout_and_the_job_keeps_its_rules_based_score(claude, workspace, tmp_path):
    (workspace / "config" / "settings.local.yaml").write_text("llm:\n  claude_code:\n    timeout_s: 1\n", encoding="utf-8")
    claude.reply(dict(result(HIGH_SCORE), sleep=30))
    started = time.monotonic()
    run = gmj("discover", "--from-file", str(jobs_file(tmp_path, 0)))
    assert run.returncode == 0, run.stderr
    assert time.monotonic() - started < 15
    shown = gmj("show", gmj("jobs", "--stage", "qualified,review,low_fit").stdout.split()[0]).stdout
    assert "(rules-based scoring)" in shown and "AI scoring failed, rules-based score kept" in shown
