"""Location tags: National or International (by where the employer hires), and Remote: Brazil, Remote: LATAM,
Remote: US and Remote: anywhere, each only when the posting says so, each with the posting's own words (in their
original case). Rules only, from the Job's location, workplace and description: no AI, nothing new stored. Jobs open
only to the US stay filtered out by the unchanged Eligibility rules, and never show Remote: US.
The rules are table tests over the pure function; the board at Seam 2 (its JSON interface, in-process), against a
throwaway workspace with the fictional example candidate. No AI."""
import pytest

from give_me_jobs.filters import eligibility
from give_me_jobs.filters.location_tags import tags


def _names(location, workplace, description, verdict=None) -> list[str]:
    return [t.name for t in tags(location, workplace, description, verdict)]


@pytest.mark.parametrize("location, workplace, description, expected", [
    # Brazil-only: a remote role in Brazil
    ("Remote - Brazil", "remote", "Own the roadmap.", ["National", "Remote: Brazil"]),
    ("São Paulo, Brazil", "remote", "Own the roadmap.", ["National", "Remote: Brazil"]),
    ("Remote", "remote", "Contrato CLT, 100% remoto para todo o Brasil.", ["National", "Remote: Brazil"]),
    # LATAM
    ("Remote - LATAM", "remote", "Own the roadmap.", ["International", "Remote: LATAM"]),
    ("Remote", "remote", "We hire across Latin America.", ["International", "Remote: LATAM"]),
    ("Americas", "remote", "", ["International", "Remote: LATAM"]),
    # worldwide
    ("Worldwide", "remote", "Work from anywhere.", ["International", "Remote: anywhere"]),
    ("Remote", "remote", "We are a fully remote team and you can work from anywhere in the world.",
     ["International", "Remote: anywhere"]),
    # US + LATAM: both, and the employer hires in several countries
    ("Remote - US; Remote - LATAM", "remote", "", ["International", "Remote: LATAM", "Remote: US"]),
    ("Remote", "remote", "We hire remotely in the US and across Latin America.",
     ["International", "Remote: LATAM", "Remote: US"]),
    # US-only: filtered out by Eligibility, so no Remote: US
    ("Remote - US", "remote", "", []),
    ("Remote", "remote", "You must be located in the United States.", []),
    # a Brazilian location with no remote statement
    ("Curitiba, Brazil", "", "Own the roadmap.", ["National"]),
    ("São Paulo, Brazil", "", "This role is not remote. Hiring in Brazil for our office.", ["National"]),
    # nothing said: no tag
    ("Remote", "remote", "Own discovery.", []),
    ("", "", "", []),
    # an office role in Brazil is still a Brazil-based role, but not remote
    ("São Paulo, Brazil - Hybrid", "hybrid", "", ["National"]),
    ("São Paulo, Brazil", "in office", "Remote-friendly hours.", ["National"]),
    # "us" in running text isn't the US
    ("Remote - LATAM", "remote", "Join us and help us grow across Latin America.", ["International", "Remote: LATAM"]),
    # an employer of record abroad hiring in Brazil
    ("Remote - Brazil", "remote", "You will be hired through our employer of record, Deel.",
     ["International", "Remote: Brazil"]),
])
def test_location_tags_follow_what_the_posting_says(location, workplace, description, expected):
    verdict = eligibility.check(location, workplace, description).status

    assert _names(location, workplace, description, verdict) == expected


@pytest.mark.parametrize("location, workplace, description, expected", [
    # "anywhere except X" is still Remote: anywhere, minus X: no tag for X
    ("Anywhere except US", "remote", "", ["International", "Remote: anywhere"]),
    ("Remote", "remote", "We hire from anywhere except the US.", ["International", "Remote: anywhere"]),
    ("Remote - Worldwide, excluding Brazil", "remote", "", ["International", "Remote: anywhere"]),
    # an excluded or negated place never gets a tag
    ("Remote", "remote", "Not open to candidates in Brazil.", []),
    ("Remote", "remote", "We hire remotely, excluding Brazil.", []),
    ("Remote", "remote", "We hire remotely, except in Brazil.", []),
    ("Remote", "remote", "We hire remotely outside of Latin America.", []),
    ("Remote", "remote", "Remote, no US candidates. We hire across Latin America.", ["International", "Remote: LATAM"]),
    ("Remote", "remote", "No candidates from Brazil, sorry. Remote across LATAM.", ["International", "Remote: LATAM"]),
    # a negation in another sentence or clause doesn't reach the place
    ("Remote", "remote", "No relocation needed, we hire across Latin America.", ["International", "Remote: LATAM"]),
    # "anywhere in <region>" tags only that region
    ("Remote", "remote", "Remote work from anywhere in LATAM.", ["International", "Remote: LATAM"]),
    ("Remote - Anywhere in LATAM", "remote", "", ["International", "Remote: LATAM"]),
    ("Remote", "remote", "Work from anywhere in the world.", ["International", "Remote: anywhere"]),
])
def test_an_excluded_or_negated_place_never_gets_a_tag(location, workplace, description, expected):
    verdict = eligibility.check(location, workplace, description).status

    assert _names(location, workplace, description, verdict) == expected


def test_us_only_jobs_stay_filtered_out():
    assert eligibility.check("Remote - US", "remote", "").status == "INELIGIBLE"
    assert eligibility.check("Remote", "remote", "You must be located in the United States.").status == "INELIGIBLE"


def test_remote_us_shows_only_on_jobs_that_pass_eligibility():
    assert "Remote: US" in _names("Remote - US; Remote - LATAM", "remote", "", "ELIGIBLE")
    assert "Remote: US" not in _names("Remote - US; Remote - LATAM", "remote", "", "INELIGIBLE")


def test_each_tag_quotes_the_location_on_the_posting_as_written():
    found = {t.name: t.evidence for t in tags("São Paulo, Brazil", "remote", "Own the roadmap.", "ELIGIBLE")}

    assert found == {"National": "Location on the posting: São Paulo, Brazil",
                     "Remote: Brazil": "Location on the posting: São Paulo, Brazil (listed as remote)"}


def test_each_tag_quotes_the_description_in_its_original_case():
    found = {t.name: t.evidence for t in tags(
        "Remote", "remote",
        "About Us. We are a Series B fintech in São Paulo.\nWe hire remotely across Latin America and the United States.",
        "ELIGIBLE")}

    assert set(found) == {"International", "Remote: LATAM", "Remote: US"}
    assert found["Remote: LATAM"].startswith("The posting says: …")
    assert "We hire remotely across Latin America and the United States" in found["Remote: LATAM"]
    assert "the United States" in found["Remote: US"]
    assert found["International"] == found["Remote: LATAM"]


@pytest.mark.parametrize("location, workplace, description, verdict, evidence", [
    ("Remote - LATAM", "remote", "Own the roadmap.", "ELIGIBLE", ["Location on the posting: Remote - LATAM"]),
    ("Remote - United States", "remote", "", "INELIGIBLE", ["Only hires in: United States"]),
    ("Remote - US", "remote", "", "INELIGIBLE", ["Only hires in: US"]),
    ("San Francisco, CA", "", "", "INELIGIBLE", ["Only hires in: CA (a US state)"]),
    ("São Paulo, Brazil - Hybrid", "hybrid", "", "INELIGIBLE",
     ["The location on the posting asks for office attendance: São Paulo, Brazil - Hybrid"]),
    ("Remote", "remote", "We are a Remote-First team (Series B). You must be located in the United States.",
     "INELIGIBLE", ["Must be located in the United States: …We are a Remote-First team (Series B). "
                    "You must be located in the United States.…"]),
    ("Remote", "remote", "We hire across Latin America, including Brazil.", "ELIGIBLE",
     ["The posting says: …We hire across Latin America, including Brazil.…"]),
    ("Worldwide", "remote", "Own discovery.", "ELIGIBLE",
     ["Location on the posting: Worldwide", "The description names no country restriction"]),
    ("Remote", "remote", "Own discovery.", "UNCLEAR", ["Says remote, but not where it hires from"]),
])
def test_eligibility_evidence_is_in_plain_words_and_quotes_the_posting_as_written(
        location, workplace, description, verdict, evidence):
    found = eligibility.check(location, workplace, description)

    assert (found.status, found.evidence) == (verdict, evidence)


# ------------------------------------------------- on the board (Seam 2)
def test_cards_carry_their_location_tags(app, sample_jobs, board):
    app.ingest(sample_jobs)
    app.evaluate()

    assert board.card("Acme AI")[1]["location_tags"] == ["International", "Remote: LATAM"]
    assert board.card("PayLatam")[1]["location_tags"] == ["National", "Remote: Brazil"]
    column, gringo = board.card("Gringo Corp")  # open only to the US: filtered out, as before
    assert (column, gringo["location_tags"]) == ("hidden", [])


def test_a_job_open_only_to_the_us_has_no_card_on_the_board(app, sample_jobs, board):
    app.ingest(sample_jobs)
    app.evaluate()

    shown = board.board()
    on_columns = [card for column in shown["columns"] for card in column["cards"]]
    assert not any(card["company"] == "Gringo Corp" for card in on_columns)  # open only to the US
    assert not any("Remote: US" in card["location_tags"] for card in on_columns + shown["hidden"]["cards"])
    assert board.card("Gringo Corp")[0] == "hidden"  # only behind the toggle, as filtered out


def test_gmj_show_words_eligibility_as_the_filtered_out_card_does(app, sample_jobs, board):
    from helpers import gmj_in_process, job_of
    app.ingest(sample_jobs)
    app.evaluate()
    stored = job_of(app, "Gringo Corp")
    older = "INELIGIBLE: location field: 'remote - us'"  # evidence stored in older words
    app.tracker.update_job(stored["uid"], eligibility_evidence=older)

    shown = gmj_in_process("show", stored["uid"])

    reason = board.card("Gringo Corp")[1]["reason"]
    assert reason == "Filtered out: Doesn't hire where you live (Only hires in: US)"
    assert f"Eligibility: {reason.removeprefix('Filtered out: ')}\n" in shown.output


def test_a_latest_search_row_carries_the_same_tags_as_its_card(app, tmp_path, board):
    from give_me_jobs import runs
    from helpers import jobs_file
    runs.daily(app, from_file=jobs_file(tmp_path, 0))  # a Run finds Acme AI (sample job 0)

    row = board.get("/api/search").json()["jobs"][0]

    assert row["location_tags"] == board.card("Acme AI")[1]["location_tags"] == ["International", "Remote: LATAM"]


def test_the_detail_shows_each_tag_with_the_postings_words_next_to_the_eligibility_verdict(app, sample_jobs, board):
    from helpers import tracked
    tracked(app, sample_jobs)

    eligibility_shown = board.get(f"/api/cards/{board.card('Acme AI')[1]['key']}").json()["eligibility"]

    assert eligibility_shown["verdict"] == "Hires where you live"
    assert eligibility_shown["evidence"][0] == "Location on the posting: Remote - LATAM"
    assert "We are a remote-first, distributed team and we hire across Latin America" in eligibility_shown["evidence"][1]
    assert eligibility_shown["tags"] == [  # board-design 06: the words are quoted once, under Eligibility, and the
        {"tag": "International", "quoted": 0},  # tags resting on them point to that quote
        {"tag": "Remote: LATAM", "quoted": 0}]


def location_tags_of(app, company: str) -> list:
    """The tags the rules give a tracked Job, each with the posting's words behind it."""
    row = next(r for r in app.tracker.jobs() if r["company"] == company)
    return tags(row["location"], row["workplace"], row["description"], row["eligibility"])


def test_the_detail_shows_each_quote_from_the_posting_once_and_every_tag_still_reaches_its_words(
        app, sample_jobs, board):
    from helpers import tracked
    tracked(app, sample_jobs)  # board-design 06

    for column in board.board()["columns"]:
        for card in column["cards"]:
            shown = board.get(f"/api/cards/{card['key']}").json()["eligibility"]
            quoted = shown["evidence"] + list(dict.fromkeys(t["evidence"] for t in shown["tags"] if "evidence" in t))
            words = {t["tag"]: t["evidence"] if "evidence" in t else shown["evidence"][t["quoted"]] for t in shown["tags"]}

            assert len(quoted) == len(set(quoted)), card["company"]
            assert words == {t.name: t.evidence for t in location_tags_of(app, card["company"])}, card["company"]


def test_eligibility_evidence_stored_before_reads_in_plain_words_too(app, sample_jobs, board):
    from helpers import job_of, tracked
    tracked(app, sample_jobs)
    app.tracker.update_job(job_of(app, "Acme AI")["uid"],
                           eligibility_evidence="ELIGIBLE: location field: 'Remote - LATAM'; …we hire across latin america…")

    evidence = board.get(f"/api/cards/{board.card('Acme AI')[1]['key']}").json()["eligibility"]["evidence"]

    assert evidence[0] == "Location on the posting: Remote - LATAM"
    assert not any("location field" in e or "latin america" in e for e in evidence)


def test_a_verdict_the_ai_gave_keeps_the_words_it_was_given(app, sample_jobs, board):
    from helpers import job_of, tracked
    tracked(app, sample_jobs, "DevTools Inc")  # the rules say it doesn't hire where you live
    app.tracker.update_job(job_of(app, "DevTools Inc")["uid"], eligibility="ELIGIBLE",
                           eligibility_evidence='ELIGIBLE: The posting says: "We hire in Brazil"')

    shown = board.get(f"/api/cards/{board.card('DevTools Inc')[1]['key']}").json()["eligibility"]

    assert shown["evidence"] == ['The posting says: "We hire in Brazil"']


def test_the_board_reads_a_changed_posting_afresh(app, sample_jobs, board):
    """The board remembers each posting's tags by its text (it shows thousands of Jobs on each refresh): a posting
    whose location changes shows its new tags at once, and filtered-out rows' words follow theirs too."""
    from helpers import tracked
    uid = tracked(app, sample_jobs)
    assert board.card("Acme AI")[1]["location_tags"] == ["International", "Remote: LATAM"]

    app.tracker.update_job(uid, location="Remote - Brazil", description="Own the roadmap. Contrato CLT.")
    app.tracker.commit()

    assert board.card("Acme AI")[1]["location_tags"] == ["National", "Remote: Brazil"]
