#!/usr/bin/env python3
"""The maintainers' re-evaluation of self-reported entries, run by .github/workflows/reevaluate.yml.

    python3 scripts/reevaluate.py plan [--entry E] [--chunks 6]   # which entry, which task ranges (GITHUB_OUTPUT lines)
    python3 scripts/reevaluate.py fetch URL DEST                  # download an entry's data; prints the submission root
    python3 scripts/reevaluate.py record --entry E --results DIR  # write submissions/E/official.json from the chunks

`plan` picks one entry: the one named, else the oldest self-reported entry without official.json (an entry
evaluated only in part is evaluated again only when named, so that one that keeps failing blocks no other). `fetch` takes the address an entry gives in `artifacts`: an archive (.tar.gz, .tgz, .tar, .zip)
anywhere, a GitHub repository, a Hugging Face dataset, or a Zenodo record. `record` merges the verdicts of the
evaluation jobs; a task the submission holds no design and binding for is not passed.
"""
import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ARCHIVES = (".tar.gz", ".tgz", ".tar", ".zip")
MAX_BYTES = 20 << 30                      # the runner's disk, once its unused tools are removed
AGENT = {"User-Agent": "funcadbench-leaderboard-reevaluation"}


def task_count():
    return len(json.loads((ROOT / "tasks.json").read_text(encoding="utf-8"))["tasks"])


def entries():
    """{entry: metadata} of every entry, oldest first (by date, then name)."""
    found = {}
    for directory in sorted((ROOT / "submissions").iterdir()):
        meta = directory / "metadata.yaml"
        if meta.is_file():
            found[directory.name] = yaml.safe_load(meta.read_text(encoding="utf-8")) or {}
    return dict(sorted(found.items(), key=lambda item: (str(item[1].get("date", "")), item[0])))


def plan(args):
    count, listed = task_count(), entries()
    if args.entry:
        if args.entry not in listed:
            sys.exit(f"no entry {args.entry!r} under submissions/")
        chosen = args.entry
    else:
        pending = [e for e, meta in listed.items()
                   if not meta.get("status") and meta.get("artifacts")
                   and not (ROOT / "submissions" / e / "official.json").is_file()]
        chosen = pending[0] if pending else None
    if chosen and listed[chosen].get("status"):
        sys.exit(f"{chosen} is a maintainers' run (status {listed[chosen]['status']}); it is not re-evaluated")
    matrix = []
    if chosen:
        size = -(-count // args.chunks)
        for start in range(1, count + 1, size):
            matrix.append({"tasks": f"{start}-{min(start + size - 1, count)}"})
    out = {"entry": chosen or "", "artifacts": str(listed.get(chosen, {}).get("artifacts") or ""),
           "matrix": json.dumps(matrix)}
    print("\n".join(f"{k}={v}" for k, v in out.items()))


def download(url, dest):
    request = urllib.request.Request(url, headers=AGENT)
    with urllib.request.urlopen(request, timeout=120) as response, open(dest, "wb") as handle:
        total = 0
        while chunk := response.read(1 << 20):
            total += len(chunk)
            if total > MAX_BYTES:
                sys.exit(f"{url} is larger than {MAX_BYTES >> 30} GB")
            handle.write(chunk)


def extract(archive, dest):
    """Unpack an archive without letting a member land outside DEST."""
    dest.mkdir(parents=True, exist_ok=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                target = (dest / name).resolve()
                if not str(target).startswith(str(dest.resolve())):
                    sys.exit(f"{archive.name}: member {name!r} points outside the archive")
            z.extractall(dest)
    else:
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")     # refuses links and paths leaving DEST
    archive.unlink()


def fetch(args):
    url, dest = args.url, Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.rstrip("/")
    if parsed.scheme != "https":
        sys.exit("artifacts must be an https:// address")
    if path.lower().endswith(ARCHIVES):
        archive = dest / "download.bin"
        download(url, archive)
        extract(archive, dest / "data")
    elif parsed.netloc == "huggingface.co" and path.startswith("/datasets/"):
        parts = path.split("/")[2:]               # owner, name[, tree, revision, subpath...]
        revision = parts[3] if len(parts) > 3 and parts[2] == "tree" else None
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "huggingface_hub"], check=True)
        from huggingface_hub import snapshot_download
        snapshot_download(repo_id="/".join(parts[:2]), repo_type="dataset", revision=revision,
                          local_dir=dest / "data")
    elif parsed.netloc == "github.com" and len(path.split("/")) >= 3:
        parts = path.split("/")[1:]               # owner, repo[, tree, branch, subpath...]
        clone = ["git", "clone", "--depth", "1"]
        if len(parts) > 3 and parts[2] == "tree":
            clone += ["--branch", parts[3]]
        subprocess.run([*clone, f"https://github.com/{parts[0]}/{parts[1].removesuffix('.git')}.git",
                        str(dest / "data")], check=True)
        subprocess.run(["git", "lfs", "pull"], cwd=dest / "data", check=False)
    elif parsed.netloc == "zenodo.org" and re.fullmatch(r"/(records|record)/\d+", path):
        record = path.rsplit("/", 1)[1]
        request = urllib.request.Request(f"https://zenodo.org/api/records/{record}", headers=AGENT)
        files = json.load(urllib.request.urlopen(request, timeout=120)).get("files") or []
        for number, item in enumerate(files):
            name, link = item.get("key", ""), (item.get("links") or {}).get("self", "")
            if name.lower().endswith(ARCHIVES) and link.startswith("https://"):
                archive = dest / f"download-{number}.bin"
                download(link, archive)
                extract(archive, dest / "data" / str(number))
    else:
        sys.exit(f"cannot download {url}: give an archive (.tar.gz, .zip), a GitHub repository, "
                 "a Hugging Face dataset or a Zenodo record")
    print(root_of(dest / "data", task_count()))


def root_of(data, count):
    """The directory holding tasks/task-NN/{design,binding} (the shallowest one)."""
    pattern = re.compile(r"task-\d{2}")
    candidates = sorted((p.parent for p in data.rglob("tasks") if p.is_dir()
                         and any(pattern.fullmatch(c.name) for c in p.iterdir())), key=lambda p: len(p.parts))
    if not candidates:
        sys.exit("the data holds no tasks/task-NN directories")
    return candidates[0]


def record(args):
    count = task_count()
    directory = ROOT / "submissions" / args.entry
    reported = json.loads((directory / "results.json").read_text(encoding="utf-8"))["results"]
    evaluated, submitted, failed = {}, set(), set()
    for path in sorted(Path(args.results).rglob("official.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        submitted.update(summary.get("submitted") or [])
        failed.update(summary.get("not_evaluated") or [])
        for task, row in (summary.get("results") or {}).items():
            evaluated[int(task)] = row["status"]
    if not submitted:
        # No evaluation job finished (the data did not download, the installation failed...): record nothing.
        sys.exit(f"no evaluation results for {args.entry}; official.json not written")
    results = {}
    for task in range(1, count + 1):
        if task in evaluated:
            results[str(task)] = {"status": evaluated[task]}
        elif task not in submitted:
            results[str(task)] = {"status": "not_passed", "note": "no design and binding in the submission"}
    official = {"benchmark": "FunCADBench", "evaluated_by": "reevaluate.yml (FunCADBench maintainers)",
                "execution": "sandbox", "results": results}
    (directory / "official.json").write_text(json.dumps(official, indent=1) + "\n", encoding="utf-8")
    passed = sum(1 for r in results.values() if r["status"] == "passed")
    changed = sorted(int(t) for t, r in results.items() if t in reported and reported[t]["status"] != r["status"])
    lines = [f"entry={args.entry}", f"covered={len(results)}", f"passed={passed}",
             f"changed={','.join(map(str, changed))}", f"failed={','.join(map(str, sorted(failed)))}"]
    print("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("plan")
    one.add_argument("--entry", default="")
    one.add_argument("--chunks", type=int, default=6)
    two = commands.add_parser("fetch")
    two.add_argument("url")
    two.add_argument("dest")
    three = commands.add_parser("record")
    three.add_argument("--entry", required=True)
    three.add_argument("--results", required=True)
    args = parser.parse_args()
    {"plan": plan, "fetch": fetch, "record": record}[args.command](args)


if __name__ == "__main__":
    main()
