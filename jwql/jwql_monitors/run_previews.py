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
        # A separate process per program, so one crash doesn't stop the rest.
        result = subprocess.run(
            [sys.executable, "-m", MODULE, "-p", pid, *passthrough])
        if result.returncode != 0:
            failed.append(pid)

    if failed:
        sys.exit(f"{len(failed)} programs failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()