"""The "is this job still open?" check, against a fake HTTP responder (never the real posting)."""
import httpx
import pytest

from give_me_jobs.monitor import liveness
from give_me_jobs.sources.base import HTTP

JOB = {"source": "workable", "external_id": "acme-123", "url": "https://apply.workable.com/acme/j/ABC123/",
       "apply_url": "https://apply.workable.com/acme/j/ABC123/apply/"}


def _responder(status: int = 200, body: str = "", unreachable: bool = False) -> HTTP:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url == JOB["url"]  # the posting itself is what gets checked
        if unreachable:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(status, text=body)
    return HTTP(polite_delay=0, transport=httpx.MockTransport(respond))


def test_a_missing_posting_is_closed():
    is_open, why = liveness.check(JOB, _responder(404, "Not Found"))
    assert is_open is False and "404" in why


@pytest.mark.parametrize("wording", ["Sorry, this job is no longer accepting applications.",
                                     "This position has been filled", "Vaga encerrada"])
def test_a_page_that_says_the_job_is_closed_is_closed(wording):
    is_open, why = liveness.check(JOB, _responder(200, f"<html><h1>Product Manager</h1><p>{wording}</p></html>"))
    assert is_open is False and "closed" in why


def test_a_live_posting_is_open():
    page = "<html><h1>Senior Product Manager</h1><p>Remote, Latin America.</p><a>Apply for this job</a></html>"
    assert liveness.check(JOB, _responder(200, page)) == (True, "HTTP 200")


def test_an_unreachable_posting_is_assumed_open():
    is_open, why = liveness.check(JOB, _responder(unreachable=True))
    assert is_open is True and "unreachable" in why
