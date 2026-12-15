"""What a person reads to find out what the daemon did: the event feed and the log pages."""

import pytest

from noisy_studio.listener import http_api


def test_the_event_feed_returns_only_what_the_reader_has_not_seen(get, post):
    for detail in ("first", "second"):
        assert post("/event", {"kind": "hook", "detail": detail}) == (200, {"ok": True})

    _status, everything = get("/events")
    first, second = everything["events"]
    _status, new = get(f"/events?since={first['seq']}")

    assert [(event["kind"], event["detail"]) for event in everything["events"]] == [("hook", "first"), ("hook", "second")]
    assert new == {"events": [second]}


@pytest.mark.parametrize("page", ["/debug", "/logs"])
def test_log_pages_open_the_dashboard_and_always_revalidate(request_daemon, page):
    http_api.DIST_DIR.mkdir()
    (http_api.DIST_DIR / "index.html").write_text("<title>dashboard</title>")

    status, headers, payload = request_daemon("GET", page)

    assert (status, headers["Content-Type"], headers["Cache-Control"], payload) == (
        200, "text/html; charset=utf-8", "no-cache", b"<title>dashboard</title>")


@pytest.mark.parametrize("page", ["/debug", "/logs"])
def test_log_pages_explain_a_missing_build(request_daemon, page):
    status, _headers, payload = request_daemon("GET", page)

    assert (status, b"HUD not built yet" in payload) == (200, True)
