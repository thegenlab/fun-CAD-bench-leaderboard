#!/usr/bin/env python3
"""Check every leaderboard entry and build the page.

    python3 scripts/build.py            # check, then write dist/index.html
    python3 scripts/build.py --check    # check only
    python3 scripts/build.py --preview  # as the first, for a page search engines should not index

The data is embedded in site/index.html at the line `/*__DATA__*/`. The page's other files ship
beside it: site/showcase/ (case comparison and task clips, made by scripts/showcase/) and site/vendor/
(three.js) are copied to dist/ as they are.
"""
import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
# Files the page loads by relative URL, copied from site/ to dist/ beside index.html.
ASSET_DIRS = ("showcase", "vendor")
TRACKS = ("harness", "open")
MIXED = "internal-v2-mixed"
PROTOCOLS = ("v1", "paper", MIXED)
MODES = ("self-report", "official")
COMMON = ("name", "organization", "track", "date")
HARNESS = ("model", "agent", "reasoning", "protocol")
SANDBOXES = ("full", "shared-proc", "gvisor")
OPEN = ("models", "method", "human_involvement")
MEDIANS = ("active_minutes", "tokens_millions", "cost_usd")
VERDICTS = ("passed", "not_passed")
# Token usage per task in results.json, per role, as `bench report` writes it; input includes cached input.
ROLES = ("constructor", "reviewer")
USAGE = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens", "turns", "turns_with_usage")
RATES = ("input", "cached_input", "cache_write", "output")
MARKER = "/*__DATA__*/"
ROBOTS = "<!--__ROBOTS__-->"
LINKS = ("paper", "code", "harness", "leaderboard")
# `status` in metadata.yaml: the maintainers' own runs. `reference` is the paper's, `team` a later one.
STATUSES = ("reference", "team")
# The chart's colour slots (site/index.html, --v-*); every other provider is `other`, grey.
HUES = ("openai", "anthropic", "google", "zai", "moonshot", "meta", "xai", "deepseek", "other")
# What a logo in assets/providers/ may hold: shapes only, no script, style, link or reference.
SVG_TAGS = {"svg", "title", "path", "circle", "ellipse", "rect", "polygon", "polyline", "line", "g"}
SVG_ATTRS = {"d", "cx", "cy", "r", "rx", "ry", "x", "y", "x1", "y1", "x2", "y2", "width", "height", "points",
             "transform", "fill", "fill-rule", "clip-rule", "fill-opacity", "opacity", "stroke", "stroke-width",
             "stroke-linecap", "stroke-linejoin", "viewBox", "xmlns", "style"}
# Suffixes a model identifier may carry beyond the name its price is listed under: a reasoning effort or
# mode, or a date. `openai/gpt-x-high` is priced as `gpt-x` when only that has a row.
PRICE_SUFFIX = re.compile(r"-(minimal|low|medium|high|xhigh|max|thinking|reasoning|non-?thinking|"
                          r"\d{4}-?\d{2}-?\d{2}|\d{6}|\d{4})$")


def verdicts(path, task_ids, bad, *, complete):
    """{task id: passed?} from a results file; `complete` requires every task."""
    try:
        results = json.loads(path.read_text(encoding="utf-8"))["results"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        bad(f"{path.name} unreadable ({exc})")
        return None
    known = {str(i) for i in task_ids}
    if not isinstance(results, dict) or set(results) - known or (complete and set(results) != known):
        bad(f"{path.name} must cover {'exactly' if complete else 'only'} the task ids 1-{len(task_ids)}")
        return None
    found = {}
    for key, row in results.items():
        if not isinstance(row, dict) or row.get("status") not in VERDICTS:
            bad(f"{path.name} task {key}: status must be passed or not_passed")
            return None
        found[int(key)] = row["status"] == "passed"
    return found


def load_prices(problems):
    """prices.yaml: public API prices per model, USD per million tokens; {model identifier: row}."""
    try:
        rows = (yaml.safe_load((ROOT / "prices.yaml").read_text(encoding="utf-8")) or {}).get("prices") or []
    except (OSError, yaml.YAMLError, AttributeError) as exc:
        problems.append(f"prices.yaml unreadable ({exc})")
        return {}
    found = {}
    for row in rows:
        ok = isinstance(row, dict) and row.get("name") and isinstance(row.get("models"), list) and row["models"]
        ok = ok and all(isinstance(row.get(k), (int, float)) and not isinstance(row.get(k), bool) and row[k] >= 0
                        for k in ("input", "cached_input", "output"))
        ok = ok and (row.get("cache_write") is None or isinstance(row.get("cache_write"), (int, float)))
        ok = ok and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(row.get("checked", ""))) and str(row.get("source", "")).startswith("https://")
        if not ok:
            problems.append(f"prices.yaml: row {row!r} needs name, models, input, cached_input, output "
                            "(cache_write may be null), checked (YYYY-MM-DD) and an https:// source")
            continue
        for model in row["models"]:
            if str(model).lower() in found:
                problems.append(f"prices.yaml: {model} has two prices")
            found[str(model).lower()] = row
    return found


def price_of(model, prices):
    """The price row of a model identifier: its own, else the one of the name it extends (PRICE_SUFFIX), with
    any `provider/` prefix dropped."""
    model = str(model or "").lower()
    candidates = [model, model.rsplit("/", 1)[-1]]
    for name in candidates[1:]:
        while PRICE_SUFFIX.search(name):
            name = PRICE_SUFFIX.sub("", name)
            candidates.append(name)
    return next((prices[name] for name in candidates if name in prices), None)


def load_providers(problems):
    """providers.yaml: the logo and colour of each model provider; [{key, name, match, hue, svg}]."""
    try:
        rows = (yaml.safe_load((ROOT / "providers.yaml").read_text(encoding="utf-8")) or {}).get("providers") or []
    except (OSError, yaml.YAMLError, AttributeError) as exc:
        problems.append(f"providers.yaml unreadable ({exc})")
        return []
    found = []
    for row in rows:
        if not (isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k] for k in ("key", "name", "match", "logo"))
                and re.fullmatch(r"[a-z0-9][a-z0-9-]*", row["key"]) and row.get("hue") in HUES):
            problems.append(f"providers.yaml: row {row!r} needs key (lower-case letters, digits, -), name, match, "
                            f"logo and hue (one of {', '.join(HUES)})")
            continue
        if any(row["key"] == other["key"] for other in found):
            problems.append(f"providers.yaml: {row['key']} is listed twice")
            continue
        try:
            pattern = re.compile(row["match"], re.IGNORECASE)
        except re.error as exc:
            problems.append(f"providers.yaml: {row['key']}: match is not a regular expression ({exc})")
            continue
        svg = logo_of(ROOT / "assets" / "providers" / row["logo"], problems)
        if svg is not None:
            found.append({"key": row["key"], "name": row["name"], "match": pattern, "hue": row["hue"], "svg": svg})
    return found


def logo_of(path, problems):
    """The inner markup of a provider logo, after checking that it holds only shapes in a 24-unit box."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
    except (OSError, ET.ParseError) as exc:
        problems.append(f"providers.yaml: logo {path.name} unreadable ({exc})")
        return None
    local = lambda name: name.rsplit("}", 1)[-1]
    for node in root.iter():
        bad = [a for a in node.attrib if local(a) not in SVG_ATTRS]
        if local(node.tag) not in SVG_TAGS or bad or any("url(" in v or "expression" in v for v in node.attrib.values()):
            problems.append(f"assets/providers/{path.name}: only shapes ({', '.join(sorted(SVG_TAGS))}) with plain "
                            f"attributes are allowed; found <{local(node.tag)}> {' '.join(bad)}")
            return None
    if local(root.tag) != "svg" or root.get("viewBox") != "0 0 24 24":
        problems.append(f"assets/providers/{path.name}: must be an <svg> with viewBox \"0 0 24 24\"")
        return None
    inner = "".join(ET.tostring(child, encoding="unicode") for child in root if local(child.tag) != "title")
    return re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", inner.replace("ns0:", ""))


def provider_of(meta, track, providers, bad):
    """The key of an entry's model provider: `provider` in metadata.yaml, else the first match (providers.yaml)."""
    keys = [p["key"] for p in providers]
    if meta.get("provider") is not None:
        if meta["provider"] not in keys:
            bad(f"provider must be one of the keys in providers.yaml ({', '.join(keys)})")
            return None
        return meta["provider"]

    def match(text):
        return next((p["key"] for p in providers if p["match"].search(str(text or ""))), None)
    if track == "harness":
        return match(meta.get("model")) or match(meta.get("name"))
    found = {match(model) for model in meta.get("models") or []}
    return found.pop() if len(found) == 1 else None


def usage_of(path, bad):
    """{task id: {role: usage}} of the tasks whose results carry token usage."""
    results = json.loads(path.read_text(encoding="utf-8"))["results"]
    found = {}
    for key, row in results.items():
        usage = row.get("usage")
        if usage is None:
            continue
        if not isinstance(usage, dict) or set(usage) - set(ROLES):
            bad(f"{path.name} task {key}: usage must map {ROLES} to token counts")
            continue
        for role, counts in usage.items():
            if not isinstance(counts, dict) or set(counts) != set(USAGE) or any(
                    isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in counts.values()):
                bad(f"{path.name} task {key}: usage.{role} must hold the non-negative integers {', '.join(USAGE)}")
            elif counts["cached_input_tokens"] + counts["cache_write_input_tokens"] > counts["input_tokens"] \
                    or counts["turns_with_usage"] > counts["turns"]:
                bad(f"{path.name} task {key}: usage.{role}: input includes cached input and cache writes, and "
                    "turns_with_usage cannot exceed turns")
        found[int(key)] = usage
    return found


def cost_of(counts, price):
    """Estimated USD of one task's usage at a price row; a cache write without a price of its own is input."""
    write = price["input"] if price.get("cache_write") is None else price["cache_write"]
    uncached = counts["input_tokens"] - counts["cached_input_tokens"] - counts["cache_write_input_tokens"]
    return (uncached * price["input"] + counts["cached_input_tokens"] * price["cached_input"]
            + counts["cache_write_input_tokens"] * write + counts["output_tokens"] * price["output"]) / 1e6


def median(values):
    values = sorted(values)
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


def load_entry(directory, task_ids, mode, problems, prices, providers, team):
    def bad(message):
        problems.append(f"{directory.name}: {message}")

    try:
        meta = yaml.safe_load((directory / "metadata.yaml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        bad(f"metadata.yaml unreadable ({exc})")
        return None
    if not isinstance(meta, dict):
        bad("metadata.yaml must be a mapping")
        return None
    reported = verdicts(directory / "results.json", task_ids, bad, complete=True)
    official = {}
    if (directory / "official.json").is_file():
        official = verdicts(directory / "official.json", task_ids, bad, complete=False)
    if reported is None or official is None:
        return None
    usage = usage_of(directory / "results.json", bad)

    track = meta.get("track")
    if track not in TRACKS:
        bad(f"track must be one of {TRACKS}")
        return None
    for key in COMMON + (HARNESS if track == "harness" else OPEN):
        if meta.get(key) in (None, "", []):
            bad(f"metadata.yaml lacks {key}")
    if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", str(meta.get("date", ""))):
        bad("date must be YYYY-MM or YYYY-MM-DD")
    status = meta.get("status")
    reference = status == "reference"
    if status not in (None, *STATUSES):
        bad("status is set only on the maintainers' own runs (reference: the paper's, team: later ones); "
            "the check level of an entry comes from official.json")
    # The maintainers' own runs keep their data in this repository's Releases; everyone else's is in a data
    # repository of their own (README, "Your data repository").
    released = str(meta.get("artifacts") or "").startswith(team["releases"])
    if status and meta.get("organization") != team["organization"]:
        bad(f"status {status} is for the maintainers' own runs, submitted by {team['organization']!r}")
    if status and meta.get("artifacts") and not released:
        bad(f"the data of the maintainers' own runs is in this repository's Releases ({team['releases']})")
    if not status and released:
        bad("artifacts must be your own public data repository, not this repository's Releases")
    protocol, reviewer = meta.get("protocol"), meta.get("reviewer")
    if track == "harness":
        if protocol not in PROTOCOLS:
            bad(f"protocol must be one of {PROTOCOLS}")
        if (protocol == "paper") != reference:
            bad("the paper's runs, and only they, have protocol paper and status reference")
        if protocol == "paper":
            if not isinstance(reviewer, dict) or not all(reviewer.get(k) for k in ("model", "reasoning")):
                bad("a paper entry must name the fixed reviewer's model and reasoning")
        elif protocol == MIXED:
            if status != "team":
                bad("internal-v2-mixed is reserved for team runs")
            if (meta.get("model"), meta.get("agent"), meta.get("reasoning"), meta.get("sandbox")) != (
                    "gpt-6.3-astra", "codex", "high", "full"):
                bad("internal-v2-mixed requires Codex GPT-6.3 Astra high in the full sandbox")
            if reviewer != {"model": "gpt-6-astra", "agent": "codex", "reasoning": "medium"}:
                bad("internal-v2-mixed requires a fresh Codex GPT-6 Astra medium reviewer")
        elif reviewer:
            bad("protocol v1 uses the constructor's own model as reviewer")
        if meta.get("sandbox") not in (None, *SANDBOXES):
            bad(f"sandbox must be one of {SANDBOXES} (`bench report` writes it)")
    else:
        if reference or protocol or reviewer or meta.get("sandbox"):
            bad("protocol, reviewer, sandbox and status reference belong to the harness track")
        if not isinstance(meta.get("models"), list) or not all(isinstance(m, str) and m for m in meta.get("models") or []):
            bad("models must be a list of model identifiers")
    if not reference and not meta.get("artifacts"):
        bad("metadata.yaml lacks artifacts (your public data repository with the designs, bindings and trajectories)")
    elif meta.get("artifacts") and not (isinstance(meta["artifacts"], str) and meta["artifacts"].startswith("https://")):
        bad("artifacts must be the https:// address of your public data repository")
    medians = meta.get("medians") or {}
    if not isinstance(medians, dict):
        bad("medians must be a mapping")
        medians = {}
    for key, value in medians.items():
        if key not in MEDIANS or isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            bad(f"medians.{key} must be one of {MEDIANS} with a non-negative number")
    if not reference and "cost_usd" in medians:
        bad("medians.cost_usd is not entered: the leaderboard prices the token usage in results.json (prices.yaml)")
    medians = {key: medians.get(key) for key in MEDIANS}
    # Tokens and cost are the constructor's, as in the paper (Appendix E.3): medians over the tasks whose
    # constructor usage was reported, cost at the public API price of the entry's model.
    spend = None
    constructor = {task: roles["constructor"] for task, roles in usage.items()
                   if roles.get("constructor", {}).get("turns_with_usage")}
    if constructor and track == "harness":
        price = price_of(meta.get("model"), prices)
        medians["tokens_millions"] = round(median(
            [(c["input_tokens"] + c["output_tokens"]) / 1e6 for c in constructor.values()]), 2)
        medians["cost_usd"] = round(median([cost_of(c, price) for c in constructor.values()]), 2) if price else None
        spend = {"tasks": len(constructor), "turns": sum(c["turns"] for c in constructor.values()),
                 "turns_with_usage": sum(c["turns_with_usage"] for c in constructor.values()),
                 "price": price and {"name": price["name"], "checked": str(price["checked"]), "source": price["source"]}}

    # Where the maintainers evaluated a task, their verdict counts.
    final = {task: official.get(task, reported[task]) for task in task_ids}
    if status:
        check = "team"        # run and evaluated by the maintainers
    elif len(official) == len(task_ids):
        check = "evaluated"
    else:
        check = "spot-checked" if official else "self-reported"
    human = str(meta.get("human_involvement", "")).strip()
    return {
        "id": directory.name, "name": meta.get("name"), "track": track,
        "organization": meta.get("organization"),
        "model": meta.get("model"), "agent": meta.get("agent"), "reasoning": meta.get("reasoning"),
        "protocol": protocol if track == "harness" else None,
        "reviewer": reviewer if protocol in ("paper", MIXED) else None,
        # shared-proc: run in a container whose /proc the sandbox shared; gvisor: the full sandbox in a
        # gVisor kernel (PROTOCOL.md).
        "sandbox": (meta.get("sandbox") or "full") if protocol in ("v1", MIXED) else None,
        "models": meta.get("models"), "method": meta.get("method"),
        "provider": provider_of(meta, track, providers, bad),
        "autonomous": human.lower() in ("none", "no") if track == "open" else None,
        "human_involvement": human if track == "open" else None,
        "date": str(meta.get("date")), "check": check,
        "checked": len(official), "changed": sorted(t for t in official if official[t] != reported[t]),
        # In official mode a score exists only once the maintainers have evaluated every task.
        "pending": mode == "official" and check not in ("team", "evaluated"),
        "medians": medians, "spend": spend,
        "artifacts": meta.get("artifacts"), "notes": meta.get("notes"),
        "passed": [task for task in task_ids if final[task]],
    }


def collect():
    problems = []
    tasks = json.loads((ROOT / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    task_ids = [task["id"] for task in tasks]
    if task_ids != list(range(1, len(tasks) + 1)):
        problems.append("tasks.json: ids must run from 1 without gaps")
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    mode = config.get("evaluation_mode")
    if mode not in MODES:
        problems.append(f"config.yaml: evaluation_mode must be one of {MODES}")
    # Where the page's Paper and Code buttons lead; a button without an address is shown as not yet available.
    links = config.get("links") or {}
    for key, value in links.items():
        if key not in LINKS or (value and not re.fullmatch(r"https://\S+", str(value))):
            problems.append(f"config.yaml: links may hold {', '.join(LINKS)}, each an https:// address or empty")
    prices = load_prices(problems)
    providers = load_providers(problems)
    if not links.get("leaderboard") or not config.get("team"):
        problems.append("config.yaml: team (the maintainers' organization) and links.leaderboard are required")
    team = {"organization": config.get("team"), "releases": f"{links.get('leaderboard')}/releases/download/"}
    entries = []
    for directory in sorted(p for p in (ROOT / "submissions").iterdir() if p.is_dir()):
        entry = load_entry(directory, task_ids, mode, problems, prices, providers, team)
        if entry:
            entries.append(entry)
    names = [("open", e["name"]) for e in entries if e["track"] == "open"] + [
        (e["model"], e["agent"], e["reasoning"], e["protocol"]) for e in entries if e["track"] == "harness"]
    for key in {k for k in names if names.count(k) > 1}:
        problems.append(f"two entries are the same system or the same model, agent, reasoning and protocol: {key}")
    reliability = json.loads((ROOT / "data" / "reliability.json").read_text(encoding="utf-8"))
    return {"tasks": tasks, "entries": entries, "reliability": reliability, "evaluation_mode": mode,
            "links": {key: links.get(key) or None for key in LINKS},
            "providers": {p["key"]: {"name": p["name"], "hue": p["hue"], "svg": p["svg"]} for p in providers}}, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="check the entries without writing the page")
    parser.add_argument("--preview", action="store_true", help="ask search engines not to index the built page")
    args = parser.parse_args()

    data, problems = collect()
    if problems:
        print("\n".join(problems))
        return 1
    print(f"OK: {len(data['entries'])} entries, {len(data['tasks'])} tasks, evaluation mode {data['evaluation_mode']}")
    for entry in data["entries"]:
        if entry["spend"] and not entry["spend"]["price"]:
            print(f"note: {entry['id']}: no price for model {entry['model']} in prices.yaml; its cost is not shown")
        if not entry["provider"]:
            print(f"note: {entry['id']}: no provider in providers.yaml matches {entry['model'] or entry['models']}; "
                  "its column is grey, without a logo")
    if args.check:
        return 0

    template = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    if template.count(MARKER) != 1 or template.count(ROBOTS) != 1:
        print(f"site/index.html must contain {MARKER} and {ROBOTS} exactly once each")
        return 1
    template = template.replace(ROBOTS, '<meta name="robots" content="noindex, nofollow">' if args.preview else "")
    data["built"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    # "</" must not appear inside the inline script.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    out = ROOT / "dist" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(template.replace(MARKER, "window.FUNCADBENCH = " + payload + ";"), encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")
    for name in ASSET_DIRS:
        dst = out.parent / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(ROOT / "site" / name, dst)
        size = sum(f.stat().st_size for f in dst.rglob("*") if f.is_file())
        print(f"copied site/{name}/ to {dst.relative_to(ROOT)}/ ({size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
