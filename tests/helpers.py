"""Helpers shared by the test modules: sample job files and `gmj` driven in-process."""
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def jobs_file(folder: Path, *picks: int) -> Path:
    """A `--from-file` job list holding the picked sample jobs (all of them when none are picked), freshly dated."""
    data = json.loads((ROOT / "tests" / "fixtures" / "sample_jobs.json").read_text(encoding="utf-8"))
    chosen = [data[i] for i in picks] if picks else data
    fresh = [dict(job, published_at=(date.today() - timedelta(days=2)).isoformat()) for job in chosen]
    path = folder / "jobs.json"
    path.write_text(json.dumps(fresh), encoding="utf-8")
    return path


def gmj_in_process(*args: str):
    """`gmj` run inside the test process against the workspace (GMJ_HOME): its exit code and printed output."""
    from typer.testing import CliRunner

    from give_me_jobs.cli import app
    return CliRunner().invoke(app, list(args))
