"""House ops notices for the listing daily sweep (tinsnip,
architecture/docs/ops-notices, decided 2026-10-25).

A notice is one short message to a person per event. A bold headline that
fits a phone, then detail lines only when something changed, waits or
failed -- one fact per line within 40 characters, counts and deltas, never
content rows or pasted error text:

    **[/] listing sweep**

    **[/] listing sweep: changed**
    new dates 2
    changes 5

    **[!] listing sweep: FAILED**
    cloudflare challenge
    action: check cloudflare block

The glyph is the state: ok and changed are [/], pending (waits on a person
or a later run) is [~], FAILED is [!]. The verdict is written after the
scope only when it adds to the glyph, so `ok` is a headline alone (callers
still pass it). A FAILED verdict names its cause in the headline or the
first detail line. The journal and the state dir hold the detail.

Notices go to the ops channel through the signal-cli-rest-api on the
gateway box (JSON POST to <SIGNAL_URL>/v2/send, text_mode styled so the
headline renders bold); the channel is an opaque recipient id in
SIGNAL_TARGET and can change without a code change. The sender prints the
rendered text before the first send attempt on every path, so the journal
holds exactly what was sent. With SIGNAL_URL unset the notifier prints the
notice and a marker instead -- local runs and dry runs never need a Signal
service.

Env: SIGNAL_URL (base, e.g. http://signal:8080), SIGNAL_IDENTITY (the
sending number), SIGNAL_TARGET (group id or number to post to).

This module is listing's port of tinsnip's bin/notice.py (message, cause,
budget warnings) with pl's Notifier shape, since listing runs in a
container without the tinsnip checkout.
"""

import os
import re
import sys
from dataclasses import dataclass

import requests

PRODUCT = "listing"
HEADLINE_MAX = 30   # the phone shows ~25 bold characters; warn past 30
LINE_MAX = 40       # plain text fits ~40
GLYPH = {"ok": "[/]", "changed": "[/]", "pending": "[~]", "FAILED": "[!]"}

_BOILERPLATE = re.compile(r"^(For more information|Traceback|See |During handling)")


def cause(exc_or_text, limit: int = LINE_MAX) -> str:
    """One plain line of cause from an exception or error text: no class
    names, URLs, hex ids or library boilerplate. Takes the last substantive
    line, drops 'Error:' prefixes, `for url '...'` clauses, URLs and hex
    ids, then keeps whole ': '-separated segments while they fit the budget,
    so the line ends at a phrase and not mid-word; a hard cut ending '~'
    when nothing fits. Port of tinsnip bin/notice.py cause().
    """
    text = str(exc_or_text)
    lines = [l.strip() for l in text.splitlines()
             if l.strip() and not _BOILERPLATE.match(l.strip())]
    line = lines[-1] if lines else ""
    line = re.sub(r"^(Error|error|ERROR):\s*", "", line)
    line = re.sub(r"\s*for url\s*'[^']*'", "", line)
    line = re.sub(r"https?://\S+", "", line)
    line = re.sub(r"\b[0-9a-f]{12,}\b", "", line)
    line = re.sub(r"\s+", " ", line).strip(" :,")
    out = ""
    for seg in line.split(": "):
        cand = seg if not out else out + ": " + seg
        if len(cand) > limit:
            break
        out = cand
    if not out:
        out = line[:limit - 1].rstrip() + "~"
    return out


def message(scope: str, verdict: str, facts=()) -> str:
    """Bold headline plus fact lines, with budget warnings on stderr so
    the journal shows convention drift (and still sends).
    """
    glyph = GLYPH.get(verdict.split()[0] if verdict else "", GLYPH["FAILED"])
    head = f"{glyph} {PRODUCT} {scope}"
    if verdict and verdict != "ok":
        head += f": {verdict}"
    out = [f"**{head}**"]
    if len(head) > HEADLINE_MAX:
        print(f"notice: headline over {HEADLINE_MAX}: {head!r}", file=sys.stderr)
    for line in facts:
        line = str(line).strip()
        if not line:
            continue
        if len(line) > LINE_MAX:
            print(f"notice: line over {LINE_MAX}: {line!r}", file=sys.stderr)
        if " | " in line or "; " in line:
            print(f"notice: joined facts: {line!r}", file=sys.stderr)
        if "\n" in line:
            print(f"notice: newline inside a line: {line!r}", file=sys.stderr)
        out.append(line)
    return "\n".join(out)


@dataclass
class Notifier:
    """Posts notices to the ops channel via signal-cli-rest-api."""
    url: str = ""
    identity: str = ""
    target: str = ""
    dry_run: bool = False

    @classmethod
    def from_env(cls) -> "Notifier":
        return cls(
            url=os.environ.get("SIGNAL_URL", "").rstrip("/"),
            identity=os.environ.get("SIGNAL_IDENTITY", ""),
            target=os.environ.get("SIGNAL_TARGET", ""),
        )

    @property
    def live(self) -> bool:
        return bool(self.url and self.identity and self.target) and not self.dry_run

    def send(self, text: str) -> bool:
        """Send one message; returns True when delivered (or printed).

        The rendered text is printed first on every path, so the journal
        holds exactly what was sent (or what failed to send): a notice is a
        log line that also went to a person, and the journal is the
        searchable copy.
        """
        print(text, flush=True)
        if not self.live:
            print("[~] notify (no SIGNAL_URL)")
            return True
        try:
            r = requests.post(
                f"{self.url}/v2/send",
                json={"message": text, "number": self.identity,
                      "recipients": [self.target], "text_mode": "styled"},
                timeout=30,
            )
        except requests.RequestException as exc:
            print(f"notice: send failed: {exc}", file=sys.stderr)
            return False
        print(f"sent: HTTP {r.status_code}")
        return True
