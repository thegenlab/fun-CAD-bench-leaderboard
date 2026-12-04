#!/usr/bin/env python3
"""Decide whether a pull request can be merged without a maintainer.

    python3 -I gate.py --head <sha> --author <login> --report report.md [--outputs $GITHUB_OUTPUT]

Run by .github/workflows/automerge.yml in a checkout of `main`, from a copy outside the checkout. It merges
the pull request's head into the working tree without committing, looks at what the merge changes, and
reads the pull request's files only as data: nothing of the pull request is run. The verdict:

    pass        within the scope below, `build.py --check` passes and every changed entry's data opens
    fix         within the scope, but something the submitter must fix (listed in the report)
    maintainer  the pull request changes what a submitter may not; a maintainer looks at it
    skip        a team member's maintenance pull request: left to the maintainers, without a comment

What a submitter's pull request may change (anyone outside `team_members` in config.yaml):
  - add one or more new entries: submissions/<entry>/metadata.yaml and results.json, nothing else;
  - add rows to prices.yaml and providers.yaml, leaving every existing row as it is;
  - add logos as new files assets/providers/<key>.svg.
A team member's pull request may also change or remove entries and change existing rows.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path.cwd()
MARKER = "<!-- funcadbench-gate -->"
ENTRY_FILES = {"metadata.yaml", "results.json"}
ENTRY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
LOGO_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,49}\.svg")
MAX_BYTES = {"metadata.yaml": 64 << 10, "results.json": 2 << 20, ".svg": 64 << 10}
REGULAR = {"100644", "100755"}


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check)


def rows(text, key):
    try:
        data = yaml.safe_load(text) or {}
        return data, list(data.get(key) or [])
    except (yaml.YAMLError, AttributeError) as exc:
        raise ValueError(str(exc)) from None


def old(path):
    """A file as it is on main, or None."""
    result = git("show", f"HEAD:{path}", check=False)
    return result.stdout if result.returncode == 0 else None


def compare_rows(path, key, team, fix, maintainer):
    """New rows of prices.yaml or providers.yaml; existing rows only a team member may change."""
    try:
        before_doc, before = rows(old(path) or "", key)
        after_doc, after = rows((ROOT / path).read_text(encoding="utf-8"), key)
    except (OSError, ValueError) as exc:
        fix.append(f"`{path}` is not valid YAML ({exc})")
        return []
    if team:
        return [r for r in after if r not in before]
    rest = lambda doc: {k: v for k, v in (doc or {}).items() if k != key}
    if rest(before_doc) != rest(after_doc):
        maintainer.append(f"`{path}`: only rows may be added; the rest of the file is the maintainers'")
    missing = [r for r in before if r not in after]
    if missing:
        names = ", ".join(str(r.get("name") or r.get("key")) if isinstance(r, dict) else "?" for r in missing)
        maintainer.append(f"`{path}`: existing rows changed or removed ({names}); only new rows may be added")
    return [r for r in after if r not in before]


def opens(url, releases):
    """Whether the data address can be downloaded without logging in; this repository's Releases through the API."""
    if url.startswith(releases):
        tag, _, asset = url[len(releases):].partition("/")
        repo = releases.split("github.com/", 1)[1].split("/releases/", 1)[0]
        result = subprocess.run(["gh", "api", f"repos/{repo}/releases/tags/{tag}", "-q", "[.assets[].name]"],
                                capture_output=True, text=True)
        return result.returncode == 0 and asset in json.loads(result.stdout or "[]")
    request = urllib.request.Request(url, headers={"Range": "bytes=0-0", "User-Agent": "funcadbench-leaderboard-check"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status in (200, 206)
    except (urllib.error.URLError, OSError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--head", required=True)
    parser.add_argument("--author", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--outputs")
    args = parser.parse_args()

    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    team = args.author.lower() in {str(m).lower() for m in config.get("team_members") or []}
    releases = f"{(config.get('links') or {}).get('leaderboard')}/releases/download/"
    fix, maintainer, notes = [], [], []

    merge = git("merge", "--no-commit", "--no-ff", args.head, check=False)
    if merge.returncode != 0:
        git("merge", "--abort", check=False)
        fix.append("The pull request does not merge cleanly into `main`. Merge `main` into your branch (or "
                   "rebase on it), keep every row that `main` already has, and push again.")
        return finish(args, "fix", fix, maintainer, notes, team)

    raw = git("diff", "--cached", "--raw", "--no-renames", "-z", "HEAD").stdout.split("\0")
    changes = []
    for i in range(0, len(raw) - 1, 2):
        meta, path = raw[i], raw[i + 1]
        _, new_mode, _, _, status = meta.lstrip(":").split(" ")
        changes.append((status, path, new_mode))
    if not changes:
        fix.append("The pull request changes nothing.")

    entries = set()
    for status, path, mode in changes:
        parts = path.split("/")
        if status != "D" and mode not in REGULAR:
            maintainer.append(f"`{path}`: only plain files (no links or submodules)")
            continue
        if parts[0] == "submissions" and len(parts) == 3:
            entry, name = parts[1], parts[2]
            existed = bool(git("ls-tree", "HEAD", f"submissions/{entry}").stdout.strip())
            if team:
                if status != "D":
                    entries.add(entry)
                continue
            if existed:
                maintainer.append(f"`{path}`: changes an existing entry; only its maintainers do that")
            elif status != "A" or name not in ENTRY_FILES:
                maintainer.append(f"`{path}`: a new entry holds `metadata.yaml` and `results.json` only")
            elif not ENTRY_NAME.fullmatch(entry):
                fix.append(f"`submissions/{entry}/`: name the entry's directory with letters, digits, `.`, `_`, `-`")
            else:
                entries.add(entry)
                if (ROOT / path).stat().st_size > MAX_BYTES[name]:
                    fix.append(f"`{path}` is larger than {MAX_BYTES[name] >> 10} KB")
        elif path in ("prices.yaml", "providers.yaml") and status == "M":
            continue
        elif parts[0:2] == ["assets", "providers"] and len(parts) == 3 and (team or status == "A"):
            if status != "D" and not LOGO_NAME.fullmatch(parts[2]):
                fix.append(f"`{path}`: name a logo `<provider key>.svg` (lower-case letters, digits, `-`)")
            elif status != "D" and (ROOT / path).stat().st_size > MAX_BYTES[".svg"]:
                fix.append(f"`{path}` is larger than {MAX_BYTES['.svg'] >> 10} KB")
        elif team:
            maintainer.append(f"`{path}`")
        else:
            maintainer.append(f"`{path}`: a submission does not change this file")

    paths = {p for _, p, _ in changes}
    if "prices.yaml" in paths:
        compare_rows("prices.yaml", "prices", team, fix, maintainer)
    if "providers.yaml" in paths:
        for row in compare_rows("providers.yaml", "providers", team, fix, maintainer):
            if not isinstance(row, dict):
                continue
            if not team and row.get("hue") != "other":
                fix.append(f"`providers.yaml`: a new provider ({row.get('key')}) takes `hue: other`; the colour "
                           "slots are given by the maintainers")
            if not LOGO_NAME.fullmatch(str(row.get("logo", ""))):
                fix.append(f"`providers.yaml`: `logo` of {row.get('key')} must be a file name `<key>.svg` "
                           "in assets/providers/")

    if team and maintainer:
        return finish(args, "skip", fix, maintainer, notes, team)

    for entry in sorted(entries):
        directory = ROOT / "submissions" / entry
        if not team and {p.name for p in directory.iterdir()} != ENTRY_FILES:
            fix.append(f"`submissions/{entry}/`: needs both `metadata.yaml` and `results.json`")
            continue
        try:
            meta = yaml.safe_load((directory / "metadata.yaml").read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            fix.append(f"`submissions/{entry}/metadata.yaml` is not valid YAML ({exc})")
            continue
        if not isinstance(meta, dict):
            fix.append(f"`submissions/{entry}/metadata.yaml` must be a mapping")
            continue
        if meta.get("status") and not team:
            fix.append(f"`submissions/{entry}/metadata.yaml`: remove `status`; it marks the maintainers' own runs")
        url = str(meta.get("artifacts") or "")
        if url.startswith("https://") and not opens(url, releases):
            fix.append(f"`submissions/{entry}/`: the data address in `artifacts` does not open without logging "
                       f"in: {url}")

    # build.py reads every logo a providers.yaml row names: not while a name could point outside assets/providers.
    # It runs without the token, so that nothing it reads or prints can carry it.
    unsafe = ("not valid YAML", "merge cleanly", "`logo` of", "name a logo")
    if not maintainer and not any(word in p for p in fix for word in unsafe):
        env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
        try:
            check = subprocess.run([sys.executable, "-I", "scripts/build.py", "--check"], cwd=ROOT, env=env,
                                   capture_output=True, text=True, timeout=300)
            out = (check.stdout + check.stderr).strip().splitlines()
        except subprocess.TimeoutExpired:
            check, out = None, ["build.py --check took longer than 5 minutes (a `match` pattern in providers.yaml?)"]
        if check is None or check.returncode != 0:
            fix.extend(f"`build.py --check`: {line}" for line in out if line.strip())
        else:
            notes.extend(line for line in out if line.startswith(("OK", "note")))

    verdict = "maintainer" if maintainer else "fix" if fix else "pass"
    return finish(args, verdict, fix, maintainer, notes, team)


def finish(args, verdict, fix, maintainer, notes, team):
    git("merge", "--abort", check=False)
    head = {
        "pass": "**Automatic check passed.** The entry is merged and appears on the leaderboard within a few "
                "minutes, as self-reported. Thank you!",
        "fix": "**Automatic check: changes needed.** Push a fix to this branch and the check runs again.",
        "maintainer": "**This pull request changes more than a submission may**, so a maintainer will look at it. "
                      "To have an entry merged automatically, change only what README.md, \"Submit\", lists.",
        "skip": "",
    }[verdict]
    # Paths, addresses and check output come from the pull request: no @mention of anyone through them.
    quiet = lambda items: [p.replace("@", "@\u200b") for p in items]
    fix, maintainer, notes = quiet(fix), quiet(maintainer), quiet(notes)
    lines = [MARKER, head, ""]
    if maintainer:
        lines += ["Outside a submission's scope:", *[f"- {p}" for p in maintainer], ""]
    if fix:
        lines += ["To fix:", *[f"- {p}" for p in fix], ""]
    if notes:
        lines += ["<details><summary>build.py --check</summary>", "", "```", *notes, "```", "</details>", ""]
    lines.append(f"<sub>Checked commit {args.head[:7]} against `main`"
                 f"{' (team member)' if team else ''}. Rules: README.md, \"Submit\"; MAINTAINERS.md.</sub>")
    Path(args.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if args.outputs:
        with open(args.outputs, "a", encoding="utf-8") as handle:
            handle.write(f"verdict={verdict}\n")
    print(f"verdict: {verdict}")
    print("\n".join(lines[1:]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
