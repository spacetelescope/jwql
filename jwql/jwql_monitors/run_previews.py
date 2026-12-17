#!/usr/bin/env python
"""Run jwql's generate_preview_images.py once for each JWST program.

    python run_previews.py --dry-run
    python run_previews.py --limit 5
    python run_previews.py

Other options (--overwrite, --level3_only, --suffixes rate i2d) are passed
on to generate_preview_images.py.
"""
import argparse
import os
import subprocess
import sys

from jwql.utils.program_status import get_program_status
from jwql.utils.utils import get_config
from jwql.utils.mast_queries import get_all_programs_and_times

MODULE = "jwql.jwql_monitors.generate_preview_images"


def on_disk(program_id, filesystem):
    """True if jwql's filesystem has a folder for this program."""
    name = f"jw{program_id.zfill(5)}"
    return any(os.path.isdir(os.path.join(filesystem, access, name))
               for access in ("public", "proprietary"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry_run", "--dry-run", action="store_true",
                        help="pass --dry_run to generate_preview_images.py")
    parser.add_argument("--limit", type=int,
                        help="only process the N most recent programs")
    args, passthrough = parser.parse_known_args()
    if args.dry_run:
        # Needs a generate_preview_images.py that defines --dry_run.
        passthrough.append("--dry_run")

    filesystem = get_config()["filesystem"]
    if not os.path.isdir(filesystem):
        sys.exit(f"jwql filesystem not found: {filesystem}")

    programs = get_all_programs_and_times()  # newest first
    local = [pid for pid, _ in programs if on_disk(pid, filesystem)]
    print(f"{len(programs)} programs in MAST, {len(local)} on disk")
    local = local[:args.limit]

    failed = []
    for i, pid in enumerate(local, 1):
        print(f"[{i}/{len(local)}] program {pid}", flush=True)
        status = get_program_status(pid)

        # A separate process per program, so one crash doesn't stop the rest.
        result = subprocess.run(
            [sys.executable, "-m", MODULE, "-p", pid, *passthrough])
        if result.returncode != 0:
            failed.append(pid)

    if failed:
        sys.exit(f"{len(failed)} programs failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()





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


def needs_previews(program_id, mast_end, cutoff):
    """Return (bool, reason). mast_end and cutoff are naive UTC datetimes."""
    try:
        info = get_program_status(program_id)
    except Exception as error:
        # If in doubt, process: jwql skips previews that already exist.
        return True, f"status unknown ({error})"
    if not info["complete"]:
        return True, "not complete"
    finished = max(mast_end, info["last_end"] or mast_end)
    return finished >= cutoff, f"completed, last observed {finished:%Y-%m-%d}"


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
            print(f"Call generate_preview_images.py with PID {pid}")
            continue
        # A separate process per program, so one crash doesn't stop the rest.
        result = subprocess.run(
            [sys.executable, "-m", MODULE, "-p", pid, *passthrough])
        if result.returncode != 0:
            failed.append(pid)

    print(f"Selected {selected} programs, skipped {skipped}")
    if failed:
        sys.exit(f"{len(failed)} programs failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()