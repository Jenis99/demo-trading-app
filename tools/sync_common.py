#!/usr/bin/env python3
"""Copy common/indiamarket.py into every skill folder, so each skill works alone.

    python3 tools/sync_common.py          # copy it into skills/*/
    python3 tools/sync_common.py --check  # only report copies that differ (exit 1 if any)

Edit common/indiamarket.py, never the copies in skills/*/.
"""
import filecmp
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = ROOT / "common" / "indiamarket.py"


def main(argv):
    check = "--check" in argv
    if not SOURCE.is_file():
        print("Missing %s" % SOURCE.relative_to(ROOT))
        return 1
    skills = sorted(p for p in (ROOT / "skills").iterdir() if (p / "SKILL.md").is_file())
    stale = []
    for skill in skills:
        target = skill / "indiamarket.py"
        if target.is_file() and filecmp.cmp(SOURCE, target, shallow=False):
            continue
        stale.append(target)
        if not check:
            shutil.copyfile(SOURCE, target)
    if check:
        for target in stale:
            print("Out of date: %s" % target.relative_to(ROOT))
        print("%d of %d skills match common/indiamarket.py" % (len(skills) - len(stale), len(skills)))
        return 1 if stale else 0
    print("Copied common/indiamarket.py into %d of %d skills (the rest already matched)" % (len(stale), len(skills)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
