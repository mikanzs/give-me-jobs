"""The Preferences page: what the Candidate can change from the board, how a change is checked, and where it is saved.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate."""
import platform
import sys
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from helpers import gmj_in_process


def _preferences(board) -> dict:
    response = board.get("/api/preferences")
    assert response.status_code == 200, response.text
    return response.json()


def _values(preferences: dict) -> dict:
    """Each field's value, by section and field, as the page shows them."""
    return {s["key"]: {f["key"]: f["value"] for f in s["fields"]} for s in preferences["sections"]}


def _local(workspace, preferences: dict) -> None:
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump(preferences), encoding="utf-8")


def test_the_preferences_page_shows_the_shared_defaults_with_the_candidates_own_on_top(workspace, board):
    _local(workspace, {"search": {"max_age_days": 21, "queries": ["product owner"]}, "apply": {"max_per_day": 3}})

    shown = _values(_preferences(board))

    assert shown["search"]["queries"] == ["product owner"]
    assert shown["search"]["max_age_days"] == 21
    assert shown["search"]["apply_threshold"] == 75  # a shared default
    assert shown["applying"] == {"mode": "dry_run", "max_per_day": 3, "show_browser": False}


def test_each_apply_mode_has_a_short_name_and_says_in_full_what_it_does(workspace, board):
    applying = next(s for s in _preferences(board)["sections"] if s["key"] == "applying")  # board-design 06

    assert next(f for f in applying["fields"] if f["key"] == "mode")["options"] == [
        {"key": "dry_run", "label": "Dry run", "means": "Fills in the forms and captures them, never submits."},
        {"key": "assisted", "label": "Assisted", "means": "Fills in the forms, and you confirm each submit."},
        {"key": "auto", "label": "Auto", "means": "Submits when every guard passes."}]


def _save(board, changes: dict, **flags):
    """A change saved from the Preferences page, as the page sends it."""
    return board.http.post("/api/preferences", json={"changes": changes, **flags},
                           headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": board.token()})


def _files(workspace) -> dict:
    """Every file of the workspace's configuration and profile, with its bytes."""
    return {p.relative_to(workspace).as_posix(): p.read_bytes()
            for folder in ("config", "profile") for p in sorted((workspace / folder).rglob("*")) if p.is_file()}


def test_saving_writes_only_the_candidates_local_preferences_and_never_the_shared_defaults(workspace, board):
    _local(workspace, {"scoring": {"fit": {"preferred_signals": ["fintech"]}}, "llm": {"provider": "none"}})
    before = _files(workspace)

    response = _save(board, {"search": {"max_age_days": 30, "queries": ["product owner", "product manager"]},
                             "applying": {"max_per_day": 2}})

    assert response.status_code == 200, response.text
    after = _files(workspace)
    assert [f for f in after if after[f] != before.get(f)] == ["config/settings.local.yaml"]
    assert sorted(after) == sorted(before)
    assert yaml.safe_load(after["config/settings.local.yaml"]) == {
        "scoring": {"fit": {"preferred_signals": ["fintech"]}}, "llm": {"provider": "none"},  # kept as they were
        "search": {"max_age_days": 30, "queries": ["product owner", "product manager"]}, "apply": {"max_per_day": 2}}
    for shown in (_values(response.json()["preferences"]), _values(_preferences(board))):
        assert (shown["search"]["max_age_days"], shown["applying"]["max_per_day"]) == (30, 2)


def test_the_board_uses_the_saved_preferences_at_once(app, sample_jobs, board):
    app.ingest(sample_jobs)
    app.evaluate()
    assert board.card("OldCo")[1]["reason"] == "Filtered out: the posting was 40 days old (your limit is 14 days)"

    assert _save(board, {"search": {"max_age_days": 30}}).status_code == 200

    assert board.card("OldCo")[1]["reason"] == "Filtered out: the posting was 40 days old (your limit is 30 days)"


REFUSED = {  # a change the Preferences page refuses -> the plain reason it gives
    "a posting age of 0 days": ({"search": {"max_age_days": 0}},
                                "Freshness: oldest posting to consider (days): enter a whole number from 1 to 365."),
    "a posting age in words": ({"search": {"max_age_days": "two weeks"}},
                               "Freshness: oldest posting to consider (days): enter a whole number from 1 to 365."),
    "no search terms": ({"search": {"queries": ["  ", ""]}}, "Search terms: enter at least one."),
    "a search term that isn't text": ({"search": {"queries": [42]}}, "Search terms: enter one per line."),
    "a Fit score over 100": ({"search": {"apply_threshold": 101}},
                             "Qualified at a Fit score of at least: enter a whole number from 0 to 100."),
    "an Apply mode that doesn't exist": ({"applying": {"mode": "yolo"}},
                                         "Apply mode: choose one of Dry run, Assisted or Auto."),
    "500 applications a day": ({"applying": {"max_per_day": 500}},
                               "Most applications submitted per day: enter a whole number from 1 to 50."),
    "a browser choice that isn't yes or no": ({"applying": {"show_browser": "yes"}},
                                              "Show the browser while applying: choose yes or no."),
    "a Preference the page doesn't have": ({"search": {"salary": 1}}, "The Preferences page can't change this."),
    "a file location": ({"paths": {"answers": "elsewhere.yaml"}}, "The Preferences page can't change this."),
    "a section that isn't a set of fields": ({"search": ["product owner"]}, "The Preferences page can't change this."),
    "nothing": ({}, "There's nothing to save."),
    "a change that isn't a set of sections": (["search"], "There's nothing to save."),
}


@pytest.mark.parametrize("change", REFUSED)
def test_an_invalid_value_is_refused_with_a_plain_reason_and_nothing_is_saved(workspace, board, change):
    changes, reason = REFUSED[change]
    _local(workspace, {"search": {"max_age_days": 21}})
    before, shown = _files(workspace), _preferences(board)

    response = _save(board, changes)

    assert response.status_code == 400, response.text
    assert response.json()["error"] == reason
    assert _files(workspace) == before and _preferences(board) == shown


def test_every_invalid_value_of_a_change_is_named_and_none_of_the_change_is_saved(workspace, board):
    before = _files(workspace)

    response = _save(board, {"search": {"max_age_days": 30, "queries": []}, "applying": {"max_per_day": 0}})

    assert response.status_code == 400
    assert [(p["section"], p["key"]) for p in response.json()["problems"]] == [("search", "queries"),
                                                                                ("applying", "max_per_day")]
    assert _files(workspace) == before


def test_thresholds_that_contradict_each_other_are_refused(workspace, board):
    _local(workspace, {"scoring": {"apply_threshold": 80}})

    response = _save(board, {"search": {"review_threshold": 85}})

    assert response.status_code == 400
    assert response.json()["error"] == ("The Review queue threshold (85) can't be above the Qualified threshold "
                                        "(80).")
    assert _save(board, {"search": {"review_threshold": 85, "apply_threshold": 90}}).status_code == 200
    response = _save(board, {"search": {"heuristic_prefilter": 86}})
    assert response.json()["error"] == ("The threshold for asking the AI (86) can't be above the Review queue "
                                        "threshold (85).")


ALL_SOURCES = {"company_boards": True, "remotive": True, "remoteok": True, "himalayas": True, "jobicy": True,
               "getonbrd": True, "jobspresso": True, "productjobsanywhere": True,
               "workingnomads": False, "linkedin_alert_emails": True}


def test_the_candidate_turns_sources_on_and_off_and_the_next_run_searches_only_those(workspace, board, monkeypatch):
    assert _values(_preferences(board))["search"]["sources"] == ALL_SOURCES  # the shared defaults
    asked = []
    from give_me_jobs.sources import remote_boards
    for name in remote_boards.BOARDS:
        monkeypatch.setitem(remote_boards.BOARDS, name, lambda http, queries, name=name: asked.append(name) or [])

    response = _save(board, {"search": {"sources": {"remoteok": False, "jobicy": False, "company_boards": False}}})

    assert response.status_code == 200, response.text
    assert yaml.safe_load((workspace / "config" / "settings.local.yaml").read_text(encoding="utf-8")) == {
        "search": {"sources": {"remoteok": False, "jobicy": False, "company_boards": False}}}
    assert _values(_preferences(board))["search"]["sources"] == {
        **ALL_SOURCES, "remoteok": False, "jobicy": False, "company_boards": False}
    from give_me_jobs import sources
    from give_me_jobs.config import read_settings
    sources.discover(read_settings(workspace), http=object())
    assert asked == ["remotive", "himalayas", "getonbrd", "jobspresso", "productjobsanywhere"]


def test_a_saved_source_no_longer_offered_is_ignored_and_dropped_when_the_sources_are_saved(workspace, board):
    # a switch saved before We Work Remotely was removed, with every source offered now off
    _local(workspace, {"search": {"sources": {**{name: False for name in ALL_SOURCES}, "weworkremotely": True}}})
    assert "weworkremotely" not in _values(_preferences(board))["search"]["sources"]

    response = _save(board, {"search": {"sources": {"remotive": False}}})

    assert (response.status_code, response.json()["error"]) == (400, "Where to search: keep at least one source on.")
    response = _save(board, {"search": {"sources": {"remotive": True}}})
    assert response.status_code == 200, response.text
    saved = yaml.safe_load((workspace / "config" / "settings.local.yaml").read_text(encoding="utf-8"))
    assert saved["search"]["sources"] == {**{name: False for name in ALL_SOURCES}, "remotive": True}


@pytest.mark.parametrize("change, reason", [
    ({"linkedin_scraping": True}, "Where to search: choose from the sources listed."),
    ({"remotive": "off"}, "Where to search: turn each source on or off."),
    (["remotive"], "Where to search: turn each source on or off."),
    ({name: False for name in ALL_SOURCES}, "Where to search: keep at least one source on."),
])
def test_an_invalid_choice_of_sources_is_refused(workspace, board, change, reason):
    before = _files(workspace)

    response = _save(board, {"search": {"sources": change}})

    assert (response.status_code, response.json()["error"]) == (400, reason)
    assert _files(workspace) == before


SHARED_WATCHLIST = [{"name": "Acme AI", "ats": "greenhouse", "token": "acme-ai"},
                    {"name": "PayLatam", "ats": "lever", "token": "paylatam"}]


def _watchlist(workspace) -> None:
    """The shared defaults' companies to watch (config/companies.yaml)."""
    (workspace / "config" / "companies.yaml").write_text(yaml.safe_dump({"companies": SHARED_WATCHLIST}),
                                                         encoding="utf-8")


def test_the_candidate_edits_the_companies_to_watch_and_the_next_run_watches_them(workspace, board):
    _watchlist(workspace)
    assert _values(_preferences(board))["search"]["companies"] == SHARED_WATCHLIST

    own = [{"name": "PayLatam", "ats": "lever", "token": "paylatam"},
           {"name": " Ipê  Pagamentos ", "ats": "ashby", "token": " ipe-pagamentos "},
           {"name": "Ipê again", "ats": "ashby", "token": "ipe-pagamentos"}]  # the same board twice: kept once
    response = _save(board, {"search": {"companies": own}})

    assert response.status_code == 200, response.text
    watched = [{"name": "PayLatam", "ats": "lever", "token": "paylatam"},
               {"name": "Ipê Pagamentos", "ats": "ashby", "token": "ipe-pagamentos"}]
    assert _values(_preferences(board))["search"]["companies"] == watched
    assert yaml.safe_load((workspace / "config" / "settings.local.yaml").read_text(encoding="utf-8")) == {
        "search": {"companies": watched}}
    from give_me_jobs import sources
    from give_me_jobs.config import read_settings
    from helpers import FakeBoards
    _, report = sources.discover(read_settings(workspace), http=FakeBoards({}))
    assert [k for k in report if ":" in k] == ["lever:paylatam", "ashby:ipe-pagamentos"]


def test_the_page_says_a_saved_list_of_companies_replaces_the_shared_watchlist(board):
    [companies] = [f for s in _preferences(board)["sections"] for f in s["fields"] if f["key"] == "companies"]

    assert "replaces the shared watchlist" in companies["help"]


@pytest.mark.parametrize("companies, reason", [
    ([{"name": "Acme AI", "ats": "taleo", "token": "acme"}],
     "Companies to watch: the hiring system of Acme AI must be Greenhouse, Lever, Ashby, Workable or "
     "SmartRecruiters."),
    ([{"name": "Acme AI", "ats": "greenhouse", "token": "boards.greenhouse.io/acme ai"}],
     "Companies to watch: the board name of Acme AI is the last part of its job board's address, such as gitlab "
     "for boards.greenhouse.io/gitlab."),
    ([{"name": " ", "ats": "greenhouse", "token": "acme"}],
     "Companies to watch: give each company its name, its hiring system and its board name."),
    ([{"name": "Acme AI", "ats": "greenhouse"}],
     "Companies to watch: give each company its name, its hiring system and its board name."),
    ("Acme AI", "Companies to watch: give each company its name, its hiring system and its board name."),
])
def test_an_invalid_company_to_watch_is_refused(workspace, board, companies, reason):
    _watchlist(workspace)
    before = _files(workspace)

    response = _save(board, {"search": {"companies": companies}})

    assert (response.status_code, response.json()["error"]) == (400, reason)
    assert _files(workspace) == before


def test_the_candidate_chooses_the_ai_option(workspace, board, monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    shown = next(s for s in _preferences(board)["sections"] if s["key"] == "ai")
    assert {f["key"]: f["value"] for f in shown["fields"]} == {"provider": "claude_code", "base_url": ""}
    assert [o["key"] for o in shown["fields"][0]["options"]] == ["claude_code", "anthropic", "openai_compatible",
                                                                 "none"]

    local = _save(board, {"ai": {"provider": "openai_compatible", "base_url": " http://localhost:11434/v1 "}})
    assert local.status_code == 200, local.text
    assert _values(_preferences(board))["ai"] == {"provider": "openai_compatible",
                                                  "base_url": "http://localhost:11434/v1"}
    from give_me_jobs.config import read_settings
    from give_me_jobs.llm import LLM
    assert LLM(read_settings(workspace)).available  # the next Run asks that server

    assert _save(board, {"ai": {"provider": "none", "base_url": ""}}).status_code == 200
    assert yaml.safe_load((workspace / "config" / "settings.local.yaml").read_text(encoding="utf-8")) == {
        "llm": {"provider": "none", "base_url": None}}
    assert not LLM(read_settings(workspace)).available


def test_choosing_an_api_key_that_is_missing_says_where_to_put_it(workspace, board):
    response = _save(board, {"ai": {"provider": "anthropic"}})

    assert response.status_code == 200, response.text
    assert response.json()["notes"] == ["Saved. The Anthropic API key is missing: put it in the .env file as "
                                        "ANTHROPIC_API_KEY."]


@pytest.mark.parametrize("change, reason", [
    ({"provider": "gpt"}, "AI option: choose one of Claude Code, with your Claude subscription, Anthropic API key, "
                          "paid per use, A local model or another AI server (Ollama, LM Studio, OpenRouter) or No "
                          "AI: rules-based scoring only."),
    ({"provider": "openai_compatible"}, "AI server address: enter your AI server's address to use a local model or "
                                        "another AI server."),
    ({"base_url": "localhost:11434"}, "AI server address: enter an address that starts with http:// or https://, "
                                      "such as http://localhost:11434/v1."),
    ({"base_url": 11434}, "AI server address: enter an address that starts with http:// or https://, such as "
                          "http://localhost:11434/v1."),
])
def test_an_invalid_ai_option_is_refused(workspace, board, monkeypatch, change, reason):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    before = _files(workspace)

    response = _save(board, {"ai": change})

    assert (response.status_code, response.json()["error"]) == (400, reason)
    assert _files(workspace) == before


SHARED_WEIGHTS = {"pm_responsibilities": 25, "experience_seniority": 20, "technical_domain": 20,
                  "ai_data_software": 15, "company_strategy": 10, "language_collaboration": 10}


def test_the_candidate_sets_the_fit_weights_and_preferred_industries_and_the_next_run_scores_with_them(
        workspace, board, sample_jobs):
    assert _values(_preferences(board))["fit"] == {"weights": SHARED_WEIGHTS, "preferred_signals": []}

    response = _save(board, {"fit": {"weights": {"technical_domain": 15, "company_strategy": 15},
                                     "preferred_signals": ["payments", " B2B "]}})

    assert response.status_code == 200, response.text
    assert _values(_preferences(board))["fit"] == {
        "weights": {**SHARED_WEIGHTS, "technical_domain": 15, "company_strategy": 15},
        "preferred_signals": ["payments", "B2B"]}
    from helpers import job_of, reloaded
    from give_me_jobs.explanation import fit_of
    app = reloaded(workspace)
    app.ingest(sample_jobs)
    app.evaluate()
    company = next(c for c in fit_of(job_of(app, "Acme AI"))["components"] if c["key"] == "company_strategy")
    assert (company["weight"], company["points"]) == (15, 12.0)  # both signals in the posting: 80% of its points


@pytest.mark.parametrize("change, reason", [
    ({"weights": {"technical_domain": 30}}, "Fit weights: they add up to 110; make them add up to 100."),
    ({"weights": {"technical_domain": -5, "pm_responsibilities": 50}},
     "Fit weights: give each part a whole number of points from 0 to 100."),
    ({"weights": {"technical_domain": "a lot"}}, "Fit weights: give each part a whole number of points from 0 to 100."),
    ({"weights": {"salary": 10}}, "Fit weights: choose from the parts of the Fit score listed."),
    ({"preferred_signals": ["fintech", 7]}, "Preferred industries and signals: enter one per line."),
    ({"preferred_signals": ["x" * 101]},
     "Preferred industries and signals: keep each one under 100 characters."),
])
def test_invalid_fit_preferences_are_refused(workspace, board, change, reason):
    before = _files(workspace)

    response = _save(board, {"fit": change})

    assert (response.status_code, response.json()["error"]) == (400, reason)
    assert _files(workspace) == before


def test_switching_to_auto_mode_needs_an_explicit_confirmation(workspace, board):
    for not_confirmed in ({}, {"confirm_auto": "yes"}, {"confirm_auto": 1}, {"confirm_auto": False}):
        response = _save(board, {"applying": {"mode": "auto", "max_per_day": 3}}, **not_confirmed)

        assert response.status_code == 400, not_confirmed
        assert response.json()["confirm"] == "auto"
        assert response.json()["error"] == ("Auto mode submits applications on its own, without asking you, "
                                            "whenever every guard passes. Confirm that you want this.")
        assert _values(_preferences(board))["applying"]["mode"] == "dry_run"

    confirmed = _save(board, {"applying": {"mode": "auto"}}, confirm_auto=True)

    assert confirmed.status_code == 200, confirmed.text
    assert _values(_preferences(board))["applying"]["mode"] == "auto"
    assert _save(board, {"applying": {"mode": "auto", "max_per_day": 3}}).status_code == 200  # already auto
    assert _save(board, {"applying": {"mode": "assisted"}}).status_code == 200  # leaving auto needs no confirmation


SECRETS = {"ANTHROPIC_API_KEY": "sk-ant-fake-0123456789", "OPENAI_API_KEY": "sk-fake-openai-9876",
           "IMAP_USER": "candidate.example@mail.example", "IMAP_PASSWORD": "fake-mail-password-42"}


def _secrets(monkeypatch, workspace, environment: dict, env_file: dict) -> None:
    """These secrets in the board's environment and in the workspace's .env file; every other one unset."""
    for name in SECRETS:
        monkeypatch.setenv(name, environment.get(name, ""))
    (workspace / ".env").write_text("".join(f"{k}={v}\n" for k, v in env_file.items()), encoding="utf-8")


def test_secrets_show_only_whether_they_are_set_or_missing(workspace, board, monkeypatch):
    _secrets(monkeypatch, workspace, {"ANTHROPIC_API_KEY": SECRETS["ANTHROPIC_API_KEY"]},
             {"IMAP_USER": "", "IMAP_PASSWORD": f'"{SECRETS["IMAP_PASSWORD"]}"'})

    shown = _preferences(board)["secrets"]

    assert {s["name"]: s["state"] for s in shown} == {
        "Anthropic API key": "set", "API key for an AI server": "missing", "Email monitor address": "missing",
        "Email monitor app password": "set"}
    assert all(s["where"].startswith("In the .env file") for s in shown)


def test_no_preferences_response_ever_contains_a_secret_value(workspace, board, monkeypatch):
    _secrets(monkeypatch, workspace, SECRETS, SECRETS)
    env_file = (workspace / ".env").read_bytes()

    responses = [board.get("/api/preferences"),
                 _save(board, {"search": {"max_age_days": 20}}),
                 _save(board, {"search": {"max_age_days": -1}}),
                 _save(board, {"applying": {"mode": "auto"}}),
                 _save(board, {"secrets": {"ANTHROPIC_API_KEY": "sk-ant-typed-in-the-browser"}}),
                 board.get("/api/preferences")]

    assert [r.status_code for r in responses] == [200, 200, 400, 400, 400, 200]
    for response in responses:
        assert not [s for s in SECRETS.values() if s in response.text or s in str(response.headers)]
    assert responses[4].json()["error"] == ("Secrets can't be seen or changed from the board: put them in the .env "
                                            "file.")
    assert (workspace / ".env").read_bytes() == env_file
    assert not [s for s in [*SECRETS.values(), "sk-ant-typed"] if s in _files(workspace)["config/settings.local.yaml"]
                .decode("utf-8")]


def _machine_zone() -> str:
    """A time zone with this machine's UTC offset, so a time there is the same time here."""
    hours, rest = divmod(int(datetime.now().astimezone().utcoffset().total_seconds()), 3600)
    if rest:
        pytest.skip("this machine's UTC offset is not a whole number of hours")
    return f"Etc/GMT{-hours:+d}" if hours else "Etc/UTC"  # Etc/GMT+3 is UTC-3


def _scheduled(scheduler) -> dict[str, tuple[str, str]]:
    """When the (fake) scheduler starts the weekday Run and the weekly review: their days and time."""
    if platform.system() == "Windows":
        return {kind: (task["days"], task["time"]) for kind in ("daily", "weekly")
                for task in [scheduler.tasks[f"give-me-jobs-{kind}"]]}
    names = "SUN MON TUE WED THU FRI SAT".split()  # cron counts Sunday as 0
    found = {}
    for line in scheduler.crontab.splitlines():
        minute, hour, _, _, days = line.split()[:5]
        kind = "daily" if "run-daily" in line else "weekly"
        found[kind] = (",".join(names[int(d) % 7] for d in days.split(",")), f"{int(hour):02d}:{int(minute):02d}")
    return found


def _installed(workspace) -> None:
    """The schedule installed from this workspace, as setup does (on the fake scheduler)."""
    _local(workspace, {"schedule": {"timezone": _machine_zone()}})
    done = gmj_in_process("schedule", "install")
    assert done.exit_code == 0, done.output


def test_saving_the_schedule_reinstalls_the_scheduled_tasks(workspace, board, scheduler):
    _installed(workspace)
    assert _scheduled(scheduler) == {"daily": ("MON,TUE,WED,THU,FRI", "09:00"), "weekly": ("MON", "08:30")}

    response = _save(board, {"schedule": {"days": ["FRI", "MON", "WED"], "daily_time": "7:05",
                                          "weekly_day": "SUN", "weekly_time": "18:00"}})

    assert response.status_code == 200, response.text
    assert _scheduled(scheduler) == {"daily": ("MON,WED,FRI", "07:05"), "weekly": ("SUN", "18:00")}
    assert response.json()["notes"] == [
        f"Your schedule on this computer was updated: Runs on Monday, Wednesday and Friday at 07:05, and the weekly "
        f"review on Sunday at 18:00 ({_machine_zone()})."]
    assert _values(_preferences(board))["schedule"] == {"days": ["MON", "WED", "FRI"], "daily_time": "07:05",
                                                       "weekly_day": "SUN", "weekly_time": "18:00",
                                                       "timezone": _machine_zone()}


@pytest.mark.skipif(platform.system() != "Windows", reason="the windowless Python exists only on Windows")
def test_a_schedule_saved_from_the_board_started_without_a_console_runs_the_console_python(workspace, board,
                                                                                         scheduler, monkeypatch):
    _installed(workspace)
    console = Path(sys.executable)
    monkeypatch.setattr(sys, "executable", str(console.with_name("pythonw.exe")))  # the board the shortcut starts

    response = _save(board, {"schedule": {"daily_time": "07:05"}})

    assert response.status_code == 200, response.text
    for task in ("run-daily", "run-weekly"):
        wrapper = (workspace / "data" / f"{task}.cmd").read_text(encoding="utf-8")
        assert f'"{console}" -m give_me_jobs.cli' in wrapper and "pythonw" not in wrapper  # its log stays readable


def test_saving_anything_but_a_new_schedule_leaves_the_scheduled_tasks_alone(workspace, board, scheduler):
    _installed(workspace)
    calls = len(scheduler.calls)

    for change in ({"search": {"max_age_days": 20}}, {"schedule": {"daily_time": "09:00", "days": ["MON", "TUE",
                                                                                                   "WED", "THU",
                                                                                                   "FRI"]}}):
        response = _save(board, change)

        assert (response.status_code, response.json()["notes"]) == (200, [])
    assert len(scheduler.calls) == calls


def test_a_new_schedule_is_saved_but_nothing_is_scheduled_while_the_schedule_is_not_installed(workspace, board,
                                                                                                scheduler):
    response = _save(board, {"schedule": {"daily_time": "10:00"}})

    assert response.status_code == 200, response.text
    assert response.json()["notes"] == ["Saved. The schedule isn't installed on this computer, so no Run is "
                                        "scheduled yet."]
    assert scheduler.calls == [] and _values(_preferences(board))["schedule"]["daily_time"] == "10:00"


SCHEDULE_REFUSED = {
    "no day": ({"days": []}, "Run days: choose at least one day."),
    "a day that doesn't exist": ({"days": ["MON", "FUNDAY"]}, "Run days: choose days of the week."),
    "a time past midnight": ({"daily_time": "24:30"}, "Run time: enter a time such as 09:00 (24-hour clock)."),
    "a time in words": ({"weekly_time": "noon"},
                        "Weekly review time: enter a time such as 09:00 (24-hour clock)."),
    "an unknown time zone": ({"timezone": "Mars/Olympus_Mons"},
                             "Time zone: enter a time zone name such as America/Sao_Paulo."),
    "a file as the time zone": ({"timezone": "../../config/settings"},
                                "Time zone: enter a time zone name such as America/Sao_Paulo."),
}


@pytest.mark.parametrize("change", SCHEDULE_REFUSED)
def test_an_invalid_schedule_is_refused_and_nothing_is_scheduled(workspace, board, scheduler, change):
    _installed(workspace)
    calls = len(scheduler.calls)
    values, reason = SCHEDULE_REFUSED[change]

    response = _save(board, {"schedule": values})

    assert (response.status_code, response.json()["error"]) == (400, reason)
    assert len(scheduler.calls) == calls
