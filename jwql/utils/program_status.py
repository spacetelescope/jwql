#!/usr/bin/env python
"""Check whether JWST programs are complete, using STScI visit status reports.

    python program_status.py 2107 1345
"""
import sys
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime

URL = "https://www.stsci.edu/jwst-program-info/visits/?program={}&download="

# Statuses meaning no more data is expected from a visit. A repeat of a failed
# or skipped visit shows up with its own pending status. "Executed"
# implies that data are still on their way to the archive, implying that for our
# purposes, the observation is not complete.
# It's not uncommon for observations to get stuck in the "Collecting" state,
# so we include this with the list of states indicating an observation is complete.
# Complete programs will have their time since last data collection checked,
# as a way of adding in a delay for incoming data to get into the archive.
DONE = {"completed", "archived", "failed", "skipped", "collecting"}



def parse_report(xml_data):
    """Summarize one visit status report (XML bytes or str).

    "complete" is True only if every visit that hasn't been withdrawn has
    a status in DONE. Everything else counts as not done.
    "last_end" is the latest visit end time in the report, or None.
    "visits" maps "<obs><visit>", each zero-padded to 3 digits, to a tuple
    (status, end time as a datetime, or None if the report has none).
    """
    root = ET.fromstring(xml_data)
    if root.tag != "visitStatusReport":
        raise ValueError(f"Unexpected XML root element: {root.tag!r}")

    statuses, remaining, ends, visits = Counter(), [], [], {}
    for visit in root.findall("visit"):
        status = " - ".join(
            (s.text or "").strip() for s in visit.findall("status"))
        statuses[status] += 1
        end_text = (visit.findtext("endTime") or "").strip()
        # The report uses "None Found" when a visit has no end time.
        if end_text and end_text.lower() != "none found":
            end = datetime.strptime(end_text, "%b %d, %Y %H:%M:%S")
        else:
            end = None
        if end:
            ends.append(end)
        key = f"{visit.get('observation').strip().zfill(3)}" \
              f"{visit.get('visit').strip().zfill(3)}"
        visits[key] = (status, end)
        parts = {p.strip() for p in status.lower().split(" - ")}
        if "withdrawn" in parts:
            continue
        if not parts <= DONE:  # every part, e.g. of "Failed - Archived"
            remaining.append(
                (visit.get("observation"), visit.get("visit"), status))

    active = sum(n for s, n in statuses.items()
                 if "withdrawn" not in s.lower())
    return {
        "complete": active > 0 and not remaining,
        "statuses": dict(statuses),
        "remaining": remaining,  # (observation, visit, status)
        "last_end": max(ends, default=None),
        # e.g. observation 1, visit 2 -> "001002": (status, end time or None)
        "visits": visits,
    }


def get_program_status(program_id, timeout=30):
    """Download and summarize the report for one program."""
    with urllib.request.urlopen(URL.format(int(program_id)),
                                timeout=timeout) as response:
        return parse_report(response.read())


if __name__ == "__main__":
    for pid in sys.argv[1:]:
        info = get_program_status(pid)
        print(pid, "complete" if info["complete"] else "NOT complete",
              info["statuses"])
        for obs, visit, status in info["remaining"]:
            print(f"    observation {obs}, visit {visit}: {status}")
