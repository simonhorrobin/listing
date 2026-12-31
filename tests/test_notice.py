"""Tests for the ops-notice module (house format, tinsnip port)."""

import pytest

from dynamicalsystem.listing.maintenance import notice
from dynamicalsystem.listing.maintenance.notice import Notifier, cause, message


class TestMessageHeadline:
    """Headline shapes per verdict."""

    def test_ok_is_headline_alone(self):
        assert message("sweep", "ok") == "**[/] listing sweep**"

    def test_changed_appends_verdict(self):
        assert message("sweep", "changed") == "**[/] listing sweep: changed**"

    def test_pending_appends_verdict(self):
        assert message("sweep", "pending") == "**[~] listing sweep: pending**"

    def test_failed_appends_verdict(self):
        assert message("sweep", "FAILED") == "**[!] listing sweep: FAILED**"

    def test_unknown_verdict_falls_back_to_failed_glyph(self):
        assert message("sweep", "weird") == "**[!] listing sweep: weird**"

    def test_facts_become_detail_lines(self):
        text = message("sweep", "changed", ["new dates 2", "changes 5"])
        assert text.splitlines() == ["**[/] listing sweep: changed**",
                                     "new dates 2", "changes 5"]


class TestMessageBudgetWarnings:
    """Budget warnings fire on stderr (and still render)."""

    def test_over_length_line_warns(self, capsys):
        long_fact = "x" * 41
        message("sweep", "changed", [long_fact])
        assert "line over 40" in capsys.readouterr().err

    def test_joined_facts_warn(self, capsys):
        message("sweep", "changed", ["a | b"])
        assert "joined facts" in capsys.readouterr().err
        message("sweep", "changed", ["a; b"])
        assert "joined facts" in capsys.readouterr().err

    def test_newline_inside_line_warns(self, capsys):
        message("sweep", "changed", ["a\nb"])
        assert "newline inside a line" in capsys.readouterr().err

    def test_within_budget_is_silent(self, capsys):
        message("sweep", "changed", ["new dates 2"])
        captured = capsys.readouterr()
        assert captured.err == ""


class TestCause:
    """cause() reduces library text to one plain line."""

    def test_traceback_picks_last_substantive_line(self):
        text = ("Traceback (most recent call last):\n"
                "  File \"/app/main.py\", line 42, in run\n"
                "    db.query()\n"
                "ValueError: bad date 2026-13-40")
        assert cause(text) == "ValueError: bad date 2026-13-40"

    def test_long_line_keeps_fitting_segments(self):
        text = ("Traceback (most recent call last):\n"
                "  File \"/app/main.py\", line 42, in run\n"
                "    db.query()\n"
                "sqlite3.OperationalError: database is locked")
        # Whole line is 45 chars; only the first segment fits the 40 budget
        assert cause(text) == "sqlite3.OperationalError"

    def test_error_prefix_and_url_dropped(self):
        text = "Error: 403 Client Error: Forbidden for url 'https://www.bfi.org.uk/x'"
        assert cause(text) == "403 Client Error: Forbidden"

    def test_exception_object(self):
        assert cause(ValueError("bad date 2026-13-40")) == "bad date 2026-13-40"

    def test_hex_ids_dropped(self):
        assert cause("container 9f1c2ab34de5f678 not found") == "container not found"

    def test_hard_cut_ends_with_tilde(self):
        long_word = "y" * 50
        assert cause(f"prefix {long_word}", limit=40) == "prefix " + "y" * 32 + "~"

    def test_keeps_whole_segments_while_they_fit(self):
        text = "short: a much longer second segment that will not fit the budget at all"
        result = cause(text, limit=40)
        assert result == "short"
        assert len(result) <= 40


class TestNotifier:
    """Send behaviour: journal-first, dry fallback, live post."""

    def test_not_live_prints_text_then_marker(self, capsys):
        n = Notifier()
        assert n.send("hello") is True
        out = capsys.readouterr().out
        assert out.index("hello") < out.index("[~] notify (no SIGNAL_URL)")

    def test_dry_run_is_not_live_even_with_env(self, monkeypatch):
        monkeypatch.setenv("SIGNAL_URL", "http://signal:8080")
        monkeypatch.setenv("SIGNAL_IDENTITY", "+1")
        monkeypatch.setenv("SIGNAL_TARGET", "group-1")
        n = Notifier.from_env()
        n.dry_run = True
        assert not n.live

    def test_from_env_strips_trailing_slash(self, monkeypatch):
        monkeypatch.setenv("SIGNAL_URL", "http://signal:8080/")
        monkeypatch.setenv("SIGNAL_IDENTITY", "+1")
        monkeypatch.setenv("SIGNAL_TARGET", "group-1")
        n = Notifier.from_env()
        assert n.url == "http://signal:8080"
        assert n.live

    def test_live_posts_and_prints_first(self, monkeypatch, capsys):
        calls = []

        class FakeResponse:
            status_code = 201

        def fake_post(url, json, timeout):
            calls.append((url, json, timeout))
            # Journal-first: the text must already be printed when we post
            assert "hello" in capsys.readouterr().out
            return FakeResponse()

        monkeypatch.setattr(notice.requests, "post", fake_post)
        n = Notifier(url="http://signal:8080", identity="+1", target="group-1")
        assert n.send("hello") is True

        url, body, timeout = calls[0]
        assert url == "http://signal:8080/v2/send"
        assert body == {"message": "hello", "number": "+1",
                        "recipients": ["group-1"], "text_mode": "styled"}
        assert timeout == 30
        assert "sent: HTTP 201" in capsys.readouterr().out

    def test_live_failure_returns_false_and_warns(self, monkeypatch, capsys):
        def fake_post(url, json, timeout):
            raise notice.requests.RequestException("boom")

        monkeypatch.setattr(notice.requests, "post", fake_post)
        n = Notifier(url="http://signal:8080", identity="+1", target="group-1")
        assert n.send("hello") is False
        captured = capsys.readouterr()
        assert "hello" in captured.out  # still journaled
        assert "notice: send failed: boom" in captured.err

    def test_partial_env_is_not_live(self):
        assert not Notifier(url="http://signal:8080").live
        assert not Notifier(url="", identity="+1", target="g").live
