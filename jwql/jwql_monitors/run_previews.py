"""Run jwql's generate_preview_images.py on unfinished or recently finished programs.

A program is skipped only if it is complete and its last observation ended
more than --days days ago (default 7).

Run from the environment where jwql is installed and configured, with
jwst_programs.py and program_status.py in the same folder as this file.

    python run_previews.py --dry_run
    python run_previews.py --limit 5
    python run_previews.py

Other options (--overwrite, --level3_only, --suffixes rate i2d) are passed
on to generate_preview_images.py.
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from jwql.utils.utils import get_config
from jwql.utils.mast_queries import get_all_programs_and_times
from jwql.utils.program_status import get_program_status

MODULE = "jwql.jwql_monitors.generate_preview_images"


def on_disk(program_id, filesystem):
    """True if jwql's filesystem has a folder for this program."""
    name = f"jw{program_id.zfill(5)}"
    return any(os.path.isdir(os.path.join(filesystem, access, name))
               for access in ("public", "proprietary"))

"""
def needs_previews(program_id, mast_end, cutoff):
    Return (bool, reason). mast_end and cutoff are naive UTC datetimes.
    try:
        info = get_program_status(program_id)
    except Exception as error:
        # If in doubt, process: jwql skips previews that already exist.
        return True, f"status unknown ({error})"
    if not info["complete"]:
        return True, "not complete"
    finished = max(mast_end, info["last_end"] or mast_end)
    return finished >= cutoff, f"completed, last observed {finished:%Y-%m-%d}"
"""

def needs_previews(program_id, cutoff):
    """Decide visit by visit whether previews are needed.

    Returns {visit_key: (bool, reason)}, with the same keys as the "visits"
    dictionary from get_program_status(). cutoff is a naive UTC datetime.
    A visit needs previews if it isn't done yet, or if it ended on or after
    the cutoff. Withdrawn visits never do.
    """
    visits = get_program_status(program_id)["visits"]
    result = {}
    for key, (status, end) in visits.items():
        parts = {p.strip() for p in status.lower().split(" - ")}
        ended = f", ended {end:%Y-%m-%d}" if end else ""
        if "withdrawn" in parts:
            result[key] = (False, "withdrawn")
        elif not parts <= DONE:
            result[key] = (True, f"{status}{ended}")
        elif end is not None and end >= cutoff:
            result[key] = (True, f"{status}{ended}")
        else:
            result[key] = (False, f"{status}{ended}")
    return result


def observations_needed(decisions):
    """Sorted observation numbers (3 characters) with a visit needing previews.

    Visit keys are the observation and visit numbers, 3 characters each, so
    observation 1 with visits 1-3 has keys 001001, 001002 and 001003.
    """
    return sorted({key[:3] for key, (flag, _) in decisions.items() if flag})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry_run", "--dry-run", action="store_true",
                        help="list what would be processed without running anything")
    parser.add_argument("--limit", type=int,
                        help="stop after selecting N programs")
    parser.add_argument("--verbose", action="store_true",
                        help="print the decision for every visit")
    parser.add_argument("--days", type=float, default=7,
                        help="how long to keep processing completed programs")
    args, passthrough = parser.parse_known_args()

    filesystem = get_config()["filesystem"]
    if not os.path.isdir(filesystem):
        sys.exit(f"jwql filesystem not found: {filesystem}")

    programs = get_all_programs_and_times()  # newest first
    local = [(pid, end) for pid, end in programs if on_disk(pid, filesystem)]
    print(f"{len(programs)} programs in MAST, {len(local)} on disk")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    cutoff = now - timedelta(days=args.days)

    failed, selected, skipped = [], 0, 0
    for i, (pid, _) in enumerate(local, 1):
        if args.limit is not None and selected >= args.limit:
            break
        try:
            decisions = needs_previews(pid, cutoff)
        except Exception as error:
            # If in doubt, process: jwql skips previews that already exist.
            decisions, observations = {}, None
            needed, reason = True, f"status unknown ({error})"
        else:
            wanted = [k for k, (flag, _) in decisions.items() if flag]
            observations = observations_needed(decisions) or None
            needed = bool(wanted) or not decisions
            reason = (f"{len(wanted)} of {len(decisions)} visits need previews"
                      if decisions else "report has no visits")
            if observations:
                reason += f" (observations {', '.join(observations)})"
        time.sleep(1)  # go easy on the STScI server
        print(f"[{i}/{len(local)}] program {pid}: {reason}"
              f"{'' if needed else ' - skipping'}", flush=True)
        if args.verbose:
            for key, (flag, why) in decisions.items():
                print(f"      {key}  {'yes' if flag else 'no ':3}  {why}")
        if not needed:
            skipped += 1
            continue
        selected += 1
        if args.dry_run:
            continue
        # Restrict the run to the observations that need previews. When the
        # status is unknown or the report has no visits, do the whole program.
        extra = (["--observations", json.dumps({pid: observations})]
                 if observations else [])
        # A separate process per program, so one crash doesn't stop the rest.
        result = subprocess.run(
            [sys.executable, "-m", MODULE, "-p", pid, *extra, *passthrough])
        if result.returncode != 0:
            failed.append(pid)

    print(f"Selected {selected} programs, skipped {skipped}")
    if failed:
        sys.exit(f"{len(failed)} programs failed: {', '.join(failed)}")







"""
def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry_run", "--dry-run", action="store_true",
                        help="list what would be processed without running anything")
    parser.add_argument("--limit", type=int,
                        help="stop after selecting N programs")
    parser.add_argument("--days", type=float, default=7,
                        help="how long to keep processing completed programs")
    args, passthrough = parser.parse_known_args()

    filesystem = get_config()["filesystem"]
    if not os.path.isdir(filesystem):
        sys.exit(f"jwql filesystem not found: {filesystem}")

    programs = get_all_programs_and_times()  # newest first
    local = [(pid, end) for pid, end in programs if on_disk(pid, filesystem)]
    print(f"{len(programs)} programs in MAST, {len(local)} on disk")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    cutoff = now - timedelta(days=args.days)

    failed, selected, skipped = [], 0, 0
    for i, (pid, mast_end) in enumerate(local, 1):
        if args.limit is not None and selected >= args.limit:
            break
        needed, reason = needs_previews(pid, mast_end, cutoff)
        time.sleep(1)  # go easy on the STScI server
        print(f"[{i}/{len(local)}] program {pid}: {reason}"
              f"{'' if needed else ' - skipping'}", flush=True)
        if not needed:
            skipped += 1
            continue
        selected += 1
        if args.dry_run:
            continue
        # A separate process per program, so one crash doesn't stop the rest.
        result = subprocess.run(
            [sys.executable, "-m", MODULE, "-p", pid, *passthrough])
        if result.returncode != 0:
            failed.append(pid)

    print(f"Selected {selected} programs, skipped {skipped}")
    if failed:
        sys.exit(f"{len(failed)} programs failed: {', '.join(failed)}")
"""

if __name__ == "__main__":
    main()