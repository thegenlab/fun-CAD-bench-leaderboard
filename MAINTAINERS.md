# Maintaining the leaderboard

For the people who merge entries and publish the page. Submitters need only the README.

## What is where

| Path | Content |
|---|---|
| `PROTOCOL.md` | Protocol v1: the two tracks, their rules, how scores are checked |
| `config.yaml` | `evaluation_mode`, and the addresses the page links to: paper, FunCADBench, FunCAD-Harness and this repository |
| `tasks.json` | The 46 tasks: id (1-46, as in the paper), family id, name |
| `prices.yaml` | Public API prices per model, from which the page estimates each entry's cost |
| `providers.yaml`, `assets/providers/` | Model providers: how an entry's model is matched to one, its logo and its colour on the chart |
| `submissions/<entry>/` | One entry: `metadata.yaml`, `results.json`, and `official.json` once tasks have been evaluated again |
| `data/reliability.json` | Evidence on the evaluation itself, shown on the About page: same-model binding agreement, fault injection |
| `site/index.html` | The page template |
| `site/showcase/` | The case comparison below the table and the Tasks view's clips: `showcase.js`, and the files `scripts/showcase/` made from it (models, motion, clips) |
| `site/vendor/three/` | three.js r171 (MIT), which `showcase.js` loads |
| `scripts/build.py` | Checks every entry and builds `dist/`: `index.html`, with `site/showcase/` and `site/vendor/` copied beside it |
| `scripts/showcase/` | Makes the files of `site/showcase/` from entries' designs and local re-evaluations of them (see below) |
| `.github/workflows/` | `check.yml` checks the entries of every pull request; `automerge.yml` merges entry-only pull requests (`scripts/gate.py`); `sync-site.yml` publishes the page from `main` to thegenlab.ai |
| `assets/readme/` | The logo and the link buttons of the README |

## Automatic merging

Pull requests that only add entries are merged without a maintainer. `.github/workflows/automerge.yml`
runs on every pull request (`pull_request_target`: the workflow and `scripts/gate.py` as they are on
`main`, with a token that can merge) and `gate.py` decides:

| Verdict | When | What happens |
|---|---|---|
| pass | A submitter's pull request only adds entries (`metadata.yaml`, `results.json`), rows to `prices.yaml` and `providers.yaml` (new providers take `hue: other`) and new logos; `build.py --check` passes; each new entry's `artifacts` opens without logging in | Merged; `sync-site.yml` is started (a merge by the workflow's token starts no push workflow) |
| fix | Within that scope, but the check fails, the data does not open, an entry sets `status`, or it does not merge cleanly | A comment lists what to fix, label `needs-changes`; the next push checks again |
| maintainer | It changes anything else: another entry, an existing price or provider row, scripts, workflows, links | A comment, label `needs-maintainer`; review it by hand (below) |
| skip | A team member's (`team_members` in `config.yaml`) pull request outside that scope | Nothing; maintenance pull requests are merged by hand |

Team members' pull requests may also change and remove entries and existing rows, and their entries may
set `status: team`; they are merged the same way. Nothing from a pull request is run: its files are merged
into the working tree and read as data, only after the merge is confined to the paths above does
`build.py` (from `main`, without the token) read them; links and submodules are refused. To check a pull
request without merging it: `gh workflow run automerge.yml -f pr=<number>` (report only).

Since 2 December 2026 GitHub blocks `pull_request_target` in public repositories unless an Actions
policy allows it; without one every run of `automerge.yml` ends in `startup_failure` at once. This
repository has such a policy, "Allow pull_request_target for automerge.yml" (Settings → Actions →
Policies), limited to `.github/workflows/automerge.yml` and the events `pull_request_target` and
`workflow_dispatch`. Keep it that way: allow no other workflow, and add an event there before this workflow
uses it. `gh api repos/thegenlab/fun-CAD-bench-leaderboard/actions/policies` shows it.

An automatically merged entry is self-reported. What the check cannot see is left to the maintainers
afterwards: look through new entries from time to time, evaluate a sample again (below), and remove an entry
whose data turns out incomplete or whose data address stops opening.

## Reviewing a pull request by hand

For a pull request labelled `needs-maintainer`. The check on a pull request (`scripts/build.py --check`)
covers the format only: the fields, all 46 results, the track and protocol, no duplicate of an existing
entry. Before merging, look at what it cannot see:

1. The address in `artifacts` is the submitter's own public data repository (never this repository;
   only the team's own runs, below, are in its Releases),
   opens without logging in, and holds the result and trajectories of all 46 tasks, and the design and
   binding of each task that delivered one (`bench submit` leaves them out for a task that never did).
   A harness-track submission has `redaction.json`; its trajectories still have the prompts, the
   agents' thoughts and outputs, and the token usage (see "Your data repository" in the README).
2. Model, agent and reasoning effort agree with what the submission records.
3. An open-track entry says how the system works, which models it uses and whether people took part.

A merged entry is listed as self-reported (a team run with `status: team`: team-verified).

## Prices

The page shows the constructor's tokens and estimated cost, as the paper does (Appendix E.3): per task,
the constructor's usage in `results.json` (uncached input, cache reads, cache writes, output) at the
model's prices in `prices.yaml`, then the median over the tasks with reported usage. Submitters do not
enter a cost; `build.py` refuses `medians.cost_usd` outside the paper's entries.

When an entry's model has no row, `build.py` says so (`note: ... no price`) and the page shows no cost.
Add a row with the provider's official standard rates (paid, non-batch, short-context), the identifiers
entries use for the model, the date you checked and the address of the price page. A row prices every
entry of its model, and the page names the date it was checked: when a provider changes its prices,
updating the row reprices those entries. The paper's entries keep the costs printed in the paper (rates
checked 2026-09-25).

An identifier without a row of its own is priced by the row of the name it extends: `build.py` drops a
`vendor/` prefix and suffixes of reasoning effort, mode or date (`-high`, `-thinking`, `-2026-12-01`).
List an identifier explicitly when its price differs from that name's (a thinking mode priced apart).
Submitters may add a row in their pull request (README, "Price and logo of your model"); it is merged as
submitted. Open its `source` after the merge and correct the rates if they differ. Prices in another currency are converted to USD at the
rate the row's `note` gives.

## Providers and logos

`build.py` gives each entry a provider: `provider` in its `metadata.yaml`, else the first row of
`providers.yaml` whose `match` is found in the model identifier (or the name). It prints a note for an
entry it cannot place; such a column is grey without a logo. The chart has eight colour slots (`hue`),
held by the providers with the most entries; every other provider is `other`, grey, told apart by its
logo. Give a provider a slot only by taking it from another, so that colours stay distinct. A logo is
checked to hold only plain SVG shapes before it is embedded in the page; when a submitter adds one, it is
merged with the entry: look at it on the page afterwards.

## Evaluating a submission again

**Automatically.** `.github/workflows/reevaluate.yml` evaluates every self-reported entry again, all its
tasks, with the public evaluation program (no model is called) on GitHub's runners. It starts after an
automatic merge, every night for the oldest self-reported entry without `official.json`, and by hand for a
named entry (`gh workflow run reevaluate.yml -f entry=<entry>`; this also redoes an entry evaluated only in
part). The tasks are split over six jobs (about 35 minutes for a whole submission). They download the data
from `artifacts` (an archive, a GitHub repository, a Hugging Face dataset or a Zenodo record), install the
evaluator from thegenlab/fun-CAD-bench and evaluate in its sandbox, with a token that can write nothing: the
designs are the submitter's code. A last job writes `official.json` (`scripts/reevaluate.py record`; a task
without a design and binding is not passed), commits it to `main`, updates the page, and opens an issue when
a verdict differs from the submitter's or a task could not be evaluated. The page then shows the entry as
evaluated, with the maintainers' verdicts. Until thegenlab/fun-CAD-bench is public the workflow does nothing.
It pushes to `main` itself, so protect `main` against force pushes and deletion only, not with required
reviews or checks. The team's own runs (`status`) are not evaluated again.

**By hand.** Download the submission and run the public evaluation program on all its tasks or on a sample.
It calls no model. Copy the `official.json` it writes into the entry's directory:

```bash
funcadbench evaluate <submission> -o checked --official
funcadbench evaluate <submission> -o checked --official --sample 8 --seed <seed>
```

The page takes the verdict of `official.json` for a task where there is one and the submitter's
otherwise, and shows the check level: self-reported (no `official.json`), spot-checked (some tasks) or
evaluated (all 46). `official.json` is written by maintainers, never by the submitter.

## Evaluation mode

`config.yaml` sets how scores get onto the page. Entries have the same files in both modes, so the mode
can be switched at any time.

| `evaluation_mode` | Effect |
|---|---|
| `self-report` | Every well-formed entry is listed with its score. Add `official.json` for the tasks you sample |
| `official` | An entry is listed with a score only once its `official.json` covers all 46 tasks; until then it shows as awaiting evaluation |

## Building and publishing the page

```bash
pip install -r requirements.txt
python3 scripts/build.py            # check the entries, write dist/index.html
python3 scripts/build.py --check    # check only
python3 scripts/build.py --preview  # a page that asks search engines not to index it
```

`dist/` holds `index.html`, with the data embedded, and copies of `site/showcase/` and `site/vendor/`, which
the page loads by relative URL. It makes no external requests: three.js ships with it.

## The page

The page is at https://thegenlab.ai/funcad/leaderboard/. thegenlab.ai is built from
[thegenlab/thegenlab.github.io](https://github.com/thegenlab/thegenlab.github.io); this repository keeps
GitHub Pages off. On every push to `main`, and once when the repository becomes public, `sync-site.yml`
builds `dist/` and commits `dist/index.html` to that repository as `src/projects/funcad/leaderboard/index.html`
and the rest of `dist/` as `public/funcad/leaderboard/` (mirrored: files gone from `dist/` are removed there),
which is served beside the page; its own deployment then publishes both within a few minutes. While this repository is private the workflow
publishes nothing.

It pushes with a deploy key: the public half is a write deploy key of thegenlab.github.io titled
`fun-CAD-bench-leaderboard sync`, the private half this repository's Actions secret `SITE_DEPLOY_KEY`.
The key needs admin on thegenlab.github.io, and the organisation must allow deploy keys (an owner's
setting: `gh api -X PATCH orgs/thegenlab -F deploy_keys_enabled_for_repositories=true`); the secret needs
write on this repository. The key is ECDSA P-384: after the NSA's advisory of December 2026 the 256-bit
curves (Ed25519, P-256) are in doubt, and GitHub does not yet accept the post-quantum
`ssh-mldsa44-ed25519` keys; once it does, replace the key with one. To replace the key:

```bash
ssh-keygen -t ecdsa -b 384 -N "" -C "fun-CAD-bench-leaderboard sync" -f site_key
gh repo deploy-key add site_key.pub -R thegenlab/thegenlab.github.io -w -t "fun-CAD-bench-leaderboard sync"
gh secret set SITE_DEPLOY_KEY -R thegenlab/fun-CAD-bench-leaderboard < site_key
rm site_key site_key.pub
```

To test the sync while the repository is private, run the workflow by hand with a branch other than
`main` (`gh workflow run sync-site.yml -f branch=leaderboard-sync-test`): it pushes the page to that
branch of thegenlab.github.io, which you then delete.

## The case comparison and the task clips

Below the table the page compares, in 3D, the passing design of a task with failing designs of other
entries, the failing parts in red; the Tasks view shows a looping clip of one passing design per task.
Their files in `site/showcase/` are made by hand, not by the workflows, because they need each design
evaluated again: the entries' archives hold the verdicts but not the per-check results.

1. Evaluate the designs with FunCADBench: `funcadbench eval --task N --design D --binding B -o
   WORK/evals/<entry>__tN --no-sandbox`. Keep a clip's design only if it passes again.
2. `scripts/showcase/step2glb.py` turns a design into a model; `scripts/showcase/build.py WORK site/showcase`
   writes `showcase.json`, `glb/` and `anim/`. Its `CASES` and `REFERENCE` pick the comparison;
   failing parts follow from the evaluator's output, and `OVERRIDES` holds the few read by hand, each with its basis.
3. `scripts/showcase/clips.py WORK site/showcase` renders the clips with headless Chromium (the usage is
   at the top of the file).

Remove files a new run no longer writes (`glb/`, `anim/`, `clips/`) before committing.

## The paper's entries

The four entries dated 2026-09 are the paper's runs. In `metadata.yaml` they have `protocol: paper`,
`status: reference` and the fixed `reviewer` (`model`, `agent`, `reasoning`); no other entry may use
these. `source` names where the numbers come from (Table 8 and Fig. 6 of the paper).

## The team's own runs

Runs of the FunCADBench team itself (`organization` as `team` in `config.yaml`) are shown as
team-verified: the team ran them and evaluated every task. Their data is in this repository's Releases,
one release per entry named `submission-<entry directory>`, holding `<entry directory>_submission.tar.gz`
(`bench submit` output, redacted), and `artifacts` points at that file. In `metadata.yaml` they have
`status: team` (the paper's four keep `status: reference`); `build.py` refuses the status for any other
organization, a team run whose `artifacts` is elsewhere, and a submitter's entry whose `artifacts` is in
these Releases. A team member's pull request for a new run carries `status: team`
(add it before merging if it is missing) and is merged as team-verified.
