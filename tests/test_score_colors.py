"""Scores colored by chance: each Fit score and ATS match carries a plain chance (high, medium or low), from its
existing meaning only (the Fit score's word, the ATS match's tier), the same on cards, Latest search rows and the
card detail; the page colors it, with the word and the tier still in the text.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate.
The AI is faked."""
import re

import pytest

from give_me_jobs import runs

from helpers import ACME_REQUIREMENTS, FIT_PAYLOAD, FakeAI, job_of, jobs_file, met, tracked


def _scored(app, company: str, total: int, rated: list[dict] = ()) -> str:
    """The company's Job scored again by the fake AI at this Fit score (each part the same share of its weight), with
    Acme AI's requirements rated as given; its uid."""
    uid = job_of(app, company)["uid"]
    scores = {part: weight * total / 100 for part, weight in app.fit_prefs.weights.items()}
    app.llm = FakeAI({**FIT_PAYLOAD, "scores": scores, "requirements": ACME_REQUIREMENTS, "ratings": list(rated)})
    app.evaluate([uid], force=True)
    return uid


@pytest.mark.parametrize("total, word, chance", [
    (90, "Excellent", "high"), (80, "Strong", "high"), (70, "Possible", "medium"), (50, "Low", "low")])
def test_a_cards_fit_score_carries_its_chance_from_its_word(app, sample_jobs, board, total, word, chance):
    tracked(app, sample_jobs)
    _scored(app, "Acme AI", total)

    assert board.card("Acme AI")[1]["fit"] == {"score": total, "word": word, "chance": chance}


@pytest.mark.parametrize("rated, tier, chance", [
    (met(4, 2), "A", "high"),    # every Must-have met, and more than half the Nice-to-haves
    (met(4, 0), "B", "high"),    # every Must-have met
    (met(3, 3), "C", "medium"),  # 82%, but a Must-have is missing: never a sure thing
    (met(2, 0), "D", "low")])
def test_a_cards_ats_match_carries_its_tier_and_its_chance_from_the_tier(app, sample_jobs, board, rated, tier, chance):
    tracked(app, sample_jobs)
    _scored(app, "Acme AI", 90, rated)

    ats = board.card("Acme AI")[1]["ats"]

    assert (ats["tier"], ats["chance"]) == (f"Tier {tier}", chance)


def test_an_ats_match_without_a_tier_stays_neutral(app, sample_jobs, board):
    tracked(app, sample_jobs)  # no AI: a rough estimate has no tier

    ats = board.card("Acme AI")[1]["ats"]

    assert ats["label"] == "Rough estimate (no AI)"
    assert "tier" not in ats and "chance" not in ats


def test_a_latest_search_row_and_the_card_detail_carry_the_same_chances_as_the_card(app, tmp_path, board):
    runs.daily(app, from_file=jobs_file(tmp_path, 0))  # a Run finds Acme AI (sample job 0)
    _scored(app, "Acme AI", 70, met(3, 3))  # Possible; Tier C

    card = board.card("Acme AI")[1]
    row = next(r for r in board.get("/api/search").json()["jobs"] if r["company"] == "Acme AI")
    detail = board.get(f"/api/cards/{card['key']}").json()

    assert card["fit"]["chance"] == row["fit"]["chance"] == detail["fit"]["chance"] == "medium"
    assert card["ats"]["chance"] == row["ats"]["chance"] == detail["ats"]["chance"] == "medium"
    assert (card["ats"]["tier"], row["ats"]["tier"]) == ("Tier C", "Tier C")
    assert (detail["ats"]["tier"], detail["ats"]["tier_means"]) == (
        "Tier C", "Tier C: more than half the Must-haves met")


def _contrast(color: str, background: str) -> float:
    """The WCAG contrast ratio of two #rrggbb colors."""
    def luminance(hex_color: str) -> float:
        rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    light, dark = sorted([luminance(color), luminance(background)], reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _colors(*themes: str) -> dict[str, str]:
    """The colors by name of a theme laid over the ones before it (dark over light), each var() read as the color it
    names in the result, as the browser resolves it."""
    found = {}
    for theme in themes:
        found.update(re.findall(r"--([a-z-]+): (#[0-9a-f]{6}|var\(--[a-z-]+\))", theme))

    def color(value: str) -> str:
        return color(found[value[6:-1]]) if value.startswith("var(") else value
    return {name: color(value) for name, value in found.items()}


def test_every_chance_color_is_readable_on_the_card_in_light_and_dark(board):
    page = board.get("/").text
    light = page.split(":root {", 1)[1].split("}", 1)[0]
    dark = page.split("@media (prefers-color-scheme: dark)", 1)[1].split(":root {", 1)[1].split("}", 1)[0]

    for colors in (_colors(light), _colors(light, dark)):
        for chance in ("high", "medium", "low"):
            for background in ("card", "bg", "panel"):  # rows and the detail, the page, a Latest search row hovered
                assert _contrast(colors[f"chance-{chance}"], colors[background]) >= 4.5, (chance, background)
