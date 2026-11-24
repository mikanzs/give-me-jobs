"""The commit guard: a versioned pre-commit hook that keeps personal data and secrets out of git (ADR-0001).

Every test runs a real `git commit` in a throwaway repository under tmp_path, with this repo's hooks directory
activated through repo-local `core.hooksPath` and a FICTIONAL local Fact bank. The real profile is never touched.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="git is not installed")

# The local Candidate of every throwaway repo: a made-up person, unrelated to profile.example/.
FACT_BANK = """\
contact:
  full_name: Joana Araújo Prado
  first_name: Joana
  last_name: Prado
  headline: Product Manager
  location: Recife, Brazil
  phone: "+55 81 98888-0199"
  email: joana.prado@example.org
"""
EMAIL = "joana.prado@example.org"


class Repo:
    def __init__(self, path: Path, env: dict):
        self.path, self.env = path, env

    def git(self, *args, check=True):
        return subprocess.run(["git", "-C", str(self.path), *args], env=self.env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", check=check)

    def write(self, rel: str, text: str) -> None:
        target = self.path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self, *paths: str, force: bool = False):
        """Stage the paths and commit through the hooks. The result's `output` holds everything git printed."""
        self.git("add", *(["-f"] if force else []), "--", *paths)
        result = self.git("commit", "-q", "-m", "change", check=False)
        result.output = result.stdout + result.stderr
        return result

    def committed(self) -> list:
        """Files in the last commit; empty while nothing has been committed."""
        result = self.git("ls-tree", "-r", "--name-only", "HEAD", check=False)
        return result.stdout.split() if result.returncode == 0 else []


def _git_env(tmp_path: Path) -> dict:
    """A clean git environment: no inherited GIT_* variables, no global or system config, a fictional author, and
    the hook launcher pointed at the interpreter running the tests."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    (tmp_path / "global.gitconfig").write_text("", encoding="utf-8")
    env.update(GIT_CONFIG_GLOBAL=str(tmp_path / "global.gitconfig"), GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="Test Author", GIT_AUTHOR_EMAIL="author@example.invalid",
               GIT_COMMITTER_NAME="Test Author", GIT_COMMITTER_EMAIL="author@example.invalid",
               VIRTUAL_ENV=sys.prefix)
    return env


def _guarded_repo(path: Path, env: dict, fact_bank: str | None = FACT_BANK) -> Repo:
    path.mkdir()
    shutil.copytree(ROOT / ".githooks", path / ".githooks")
    shutil.copy(ROOT / ".gitignore", path / ".gitignore")
    if fact_bank is not None:
        (path / "profile").mkdir()
        (path / "profile" / "master_profile.yaml").write_text(fact_bank, encoding="utf-8")
    repo = Repo(path, env)
    repo.git("init", "-q", "-b", "main")
    repo.git("config", "core.hooksPath", ".githooks")
    return repo


@pytest.fixture()
def repo(tmp_path):
    return _guarded_repo(tmp_path / "repo", _git_env(tmp_path))


def test_a_staged_file_with_the_candidates_email_is_refused_and_accepted_without_it(repo):
    repo.write("notes.md", f"Reach me at {EMAIL} any time.\n")
    refused = repo.commit("notes.md")
    assert refused.returncode != 0
    assert "notes.md" in refused.output and "email" in refused.output
    assert EMAIL not in refused.output  # the guard names the kind of match, never the value
    assert repo.committed() == []

    repo.write("notes.md", "Reach me through the board.\n")
    accepted = repo.commit("notes.md")
    assert accepted.returncode == 0, accepted.output
    assert repo.committed() == ["notes.md"]


@pytest.mark.parametrize("path", ["profile/master_profile.yaml", "profile/stories.yaml", "CLAUDE.local.md",
                                  "config/settings.local.yaml", ".env", "src/.env", "data/tracker.db",
                                  "data/applications/Acme/cv.docx"])
def test_a_personal_path_is_refused_even_when_force_added(repo, path):
    if path != "profile/master_profile.yaml":  # the Fact bank itself is already there
        repo.write(path, "nothing personal inside\n")
    refused = repo.commit(path, force=True)
    assert refused.returncode != 0
    assert f"{path}: personal path" in refused.output
    assert EMAIL not in refused.output
    assert repo.committed() == []


@pytest.mark.parametrize("text, kind", [
    ("Joana Araújo Prado", "the Candidate's name"),
    ("JOANA araújo\n  prado", "the Candidate's name"),  # any case, wrapped across lines
    ("Joana Araujo Prado", "the Candidate's name"),  # accents dropped
    ("Joana Prado", "the Candidate's name"),  # first and last name
    ("Joana.Prado@Example.ORG", "the Candidate's email"),
    ("+55 81 98888-0199", "the Candidate's phone"),
    ("(81) 98888-0199", "the Candidate's phone"),
    ("+5581988880199", "the Candidate's phone"),
    ("9 8888 0199", "the Candidate's phone"),
])
def test_the_candidates_contact_details_are_refused_in_any_common_spelling(repo, text, kind):
    repo.write("docs/about.md", f"Written by {text}.\n")
    refused = repo.commit("docs/about.md")
    assert refused.returncode != 0
    assert f"docs/about.md: {kind}" in refused.output
    assert not any(part in refused.output for part in ("Joana", "Prado", "98888", "0199"))


def test_a_linked_worktree_is_checked_against_the_main_checkouts_fact_bank(repo):
    assert repo.commit(".githooks", ".gitignore").returncode == 0  # the guard passes its own files
    worktree = Repo(repo.path.parent / "worktree", repo.env)
    repo.git("worktree", "add", "-q", "-b", "feature", str(worktree.path))
    assert not (worktree.path / "profile").exists()  # ignored, so never checked out in a worktree

    worktree.write("notes.md", f"Reach me at {EMAIL}.\n")
    refused = worktree.commit("notes.md")
    assert refused.returncode != 0
    assert "notes.md: the Candidate's email" in refused.output


def test_what_is_checked_is_the_staged_content_not_the_working_tree(repo):
    repo.write("notes.md", f"Reach me at {EMAIL}.\n")
    repo.git("add", "notes.md")
    repo.write("notes.md", "Reach me through the board.\n")  # fixed on disk, but not staged
    refused = repo.commit()
    assert refused.returncode != 0 and "notes.md: the Candidate's email" in refused.output


def test_without_a_local_fact_bank_only_the_contact_check_is_skipped(tmp_path):
    repo = _guarded_repo(tmp_path / "repo", _git_env(tmp_path), fact_bank=None)
    repo.write("notes.md", f"Reach me at {EMAIL}.\n")
    assert repo.commit("notes.md").returncode == 0  # no Candidate on this machine to compare against

    repo.write("config/llm.yaml", f"api_key: {SECRETS['anthropic'][0]}\n")
    assert "config/llm.yaml: API-key-shaped string" in repo.commit("config/llm.yaml").output
    repo.write("CLAUDE.local.md", "my rules\n")
    assert "CLAUDE.local.md: personal path" in repo.commit("CLAUDE.local.md", force=True).output


def test_an_unreadable_fact_bank_blocks_the_commit_without_echoing_it(tmp_path):
    repo = _guarded_repo(tmp_path / "repo", _git_env(tmp_path), fact_bank=f"contact: [{EMAIL}\n")
    repo.write("notes.md", "nothing personal inside\n")
    refused = repo.commit("notes.md")
    assert refused.returncode != 0
    assert "Fact bank" in refused.output
    assert EMAIL not in refused.output


def test_parts_of_the_name_and_other_numbers_are_accepted(repo):
    repo.write("docs/about.md", "Joana reviewed the lease on Prado Street. Call +55 81 98888-0198 or 4198888019977.\n")
    accepted = repo.commit("docs/about.md")
    assert accepted.returncode == 0, accepted.output


_RANDOM = "Zq8vR2mXk4Lp9Tn6Wd3Hs7Jc1Bf5Gy0AeUo"  # made up; split from each prefix so this file holds no key
SECRETS = {
    "anthropic": ("sk" + "-ant-api03-" + _RANDOM, "API-key-shaped string"),
    "openai-project": ("sk" + "-proj-" + _RANDOM, "API-key-shaped string"),
    "generic-sk": ("sk" + "-" + _RANDOM, "API-key-shaped string"),
    "github": ("gh" + "p_" + _RANDOM + "x1", "API-key-shaped string"),
    "aws": ("AK" + "IA" + "Q4ZT7EXAMPLE2KEY", "API-key-shaped string"),
    "google": ("AI" + "za" + _RANDOM, "API-key-shaped string"),
    "private-key": ("-----BEGIN " + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA\n-----END OPENSSH PRIVATE KEY-----",
                    "private key"),
}


@pytest.mark.parametrize("secret, kind", SECRETS.values(), ids=SECRETS.keys())
def test_a_key_shaped_string_is_refused_and_a_placeholder_accepted(repo, secret, kind):
    repo.write("config/llm.yaml", f"api_key: {secret}\n")
    refused = repo.commit("config/llm.yaml")
    assert refused.returncode != 0
    assert f"config/llm.yaml: {kind}" in refused.output
    assert secret.splitlines()[0] not in refused.output

    repo.write("config/llm.yaml", "api_key: sk-ant-...  # the real key goes in .env\n")
    accepted = repo.commit("config/llm.yaml")
    assert accepted.returncode == 0, accepted.output


@pytest.mark.parametrize("path", ["profile.example/master_profile.yaml", "profile.example/stories.yaml", ".env.example",
                                  "config/settings.yaml", "docs/data/notes.md", "tests/fixtures/profile/cv.md"])
def test_shared_files_that_look_like_personal_paths_are_accepted(repo, path):
    repo.write(path, "nothing personal inside\n")
    accepted = repo.commit(path)
    assert accepted.returncode == 0, accepted.output
    assert repo.committed() == [path]
