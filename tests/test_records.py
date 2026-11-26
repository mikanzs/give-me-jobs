"""The free text the agent stores in the tracker reads back as it was written: each format's writer and reader live
side by side (records.py), and the board reads only through them."""
import pytest

from give_me_jobs import records

WRITTEN = {  # a format -> values as the agent writes them, awkward ones included
    "evaluated": (records.EVALUATED, {"stage": "qualified", "score": "91", "method": "llm",
                                      "eligibility": "ELIGIBLE"}),
    "prepared": (records.PREPARED, {"cv": "Acme (AI) — CV.docx", "decision": "CUSTOM_CV", "cover": "yes",
                                    "why": "fit score 91 ≥ 85 (very high)"}),
    "a confirmation seen": (records.CONFIRMATION_SEEN, {"seen": "'Thank you for applying!'"}),
    "questions waiting": (records.QUESTIONS_WAITING, {"count": "3"}),
    "stale": (records.STALE, {"days": "40"}),
    "a title excluded": (records.TITLE_EXCLUDED, {"words": "Product Designer"}),
    "not answered": (records.NOT_ANSWERED, {"what": "notice period"}),
    "no option": (records.NO_OPTION, {"value": "Yes (I'm authorized)"}),
    "an unknown upload": (records.UNKNOWN_UPLOAD, {"label": "Portfolio (PDF)"}),
    "another country": (records.OTHER_COUNTRY, {"country": "Brazil"}),
}


@pytest.mark.parametrize("kind", WRITTEN)
def test_what_the_agent_writes_reads_back_as_it_was(kind):
    form, values = WRITTEN[kind]

    assert form.read(form.write(**values)) == values


@pytest.mark.parametrize("kind", WRITTEN)
def test_text_of_another_kind_reads_as_nothing(kind):
    form, _ = WRITTEN[kind]

    assert form.read("materials ready (offline run: not applied)") is None
    assert form.read(None) is None


def test_a_status_event_reads_back_its_status_and_note():
    known = ["Applied", "In Review", "Interview", "Info Requested"]

    assert records.read_status_event(records.status_event("In Review", "call on Friday"), known) == (
        "In Review", "call on Friday")
    assert records.read_status_event(records.status_event("Interview"), known) == ("Interview", "")
    assert records.read_status_event("Ghosted for weeks", known) is None


def test_eligibility_evidence_reads_back_each_piece():
    evidence = ["quoted from posting: \"we hire across Latin America\"", "remote"]

    assert records.eligibility_evidence("ELIGIBLE", records.eligibility_summary("ELIGIBLE", evidence)) == evidence
    assert records.eligibility_evidence("UNCLEAR", None) == []
