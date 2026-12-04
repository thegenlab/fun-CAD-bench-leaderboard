<p align="center"><img src="assets/readme/logo.svg" width="84" alt="FunCAD"></p>

<h1 align="center">FunCADBench Leaderboard</h1>

<p align="center"><b>Which models and systems can design mechanisms that actually work.</b></p>

<p align="center">
  <a href="https://thegenlab.ai/funcad/"><img src="assets/readme/project.svg" height="30" alt="Project page"></a>
  <a href="https://arxiv.org/abs/2610.26861"><img src="assets/readme/paper.svg" height="30" alt="Paper"></a>
  <a href="https://thegenlab.ai/funcad/demo/"><img src="assets/readme/demo.svg" height="30" alt="Demo"></a>
  <a href="https://github.com/thegenlab/fun-CAD-bench"><img src="assets/readme/benchmark.svg" height="30" alt="FunCADBench"></a>
  <a href="https://github.com/thegenlab/fun-CAD-harness"><img src="assets/readme/harness.svg" height="30" alt="FunCAD-Harness"></a>
  <a href="https://thegenlab.ai/funcad/leaderboard/"><img src="assets/readme/leaderboard.svg" height="30" alt="Leaderboard"></a>
</p>

## What this is

The leaderboard of [FunCADBench](https://github.com/thegenlab/fun-CAD-bench): 46 mechanism-design
tasks, each asking for a mechanism in writing and getting CAD back. A task is passed when the
delivered mechanism passes the task's functional tests in physics simulation. A program decides
that; no model judges. The score of an entry is the number of tasks passed, out of 46.

**The leaderboard: https://thegenlab.ai/funcad/leaderboard/**

There are two tracks:

| | Harness track | Open track |
|---|---|---|
| What is compared | Models, with everything else fixed | Complete systems |
| How designs are made | [FunCAD-Harness](https://github.com/thegenlab/fun-CAD-harness) drives your model through your agent CLI, in its sandbox | Any method |
| Limits | 3 h of active time and one attempt per task | None; the method is declared |

This repository holds the entries and the rules. [PROTOCOL.md](PROTOCOL.md) states the rules of both
tracks in full.

### Reference results

The four runs of the paper (September 2026, harness track, tests bound by one fixed reviewer). Their
designs, bindings, results and trajectories are in this repository's
[Releases](https://github.com/thegenlab/fun-CAD-bench-leaderboard/releases), one per run:

| Model | Agent | Tasks passed |
|---|---|---|
| Fable 5.1 | Cursor | 32 / 46 |
| GPT-6 Astra | Codex | 22 / 46 |
| Grok 4.6 | Cursor | 19 / 46 |
| Kimi K3 | Kimi CLI | 14 / 46 |

## Submit

An entry is a pull request to this repository. It adds one directory with two files, `metadata.yaml`
and `results.json`: `submissions/<yyyymm>_<model>_<agent>/` in the harness track,
`submissions/<yyyymm>_<system>_open/` in the open track.

The designs, bindings and trajectories go in a **public data repository of your own**: a Hugging Face
dataset, a GitHub repository or release, Zenodo. This repository keeps no copy. `artifacts` in
`metadata.yaml` gives the address, and the entry on the leaderboard links to it. See
[Your data repository](#your-data-repository).

### Harness track

Install [FunCAD-Harness](https://github.com/thegenlab/fun-CAD-harness#quick-start) with your agent
CLI, give it a [FunCADBench](https://github.com/thegenlab/fun-CAD-bench) checkout
([how](https://github.com/thegenlab/fun-CAD-harness#run-funcadbench)), then:

```bash
funcad bench run -a <agent> -m <model> -j 8 -o runs/my-model
funcad bench report runs/my-model --name "My Model" --organization "My Lab"   # metadata.yaml, results.json
funcad bench submit runs/my-model -o submission    # each task's design, binding, trajectories and time ledger
```

1. Look through `submission` and publish it in your data repository. `bench submit` has redacted it
   (`redaction.json`). Do not publish the run directory itself: it holds the agent's private session
   files.
2. Write the repository's address into `artifacts` of `metadata.yaml`.
3. Open the pull request with `metadata.yaml` and `results.json`.

### Open track

With [FunCADBench](https://github.com/thegenlab/fun-CAD-bench) alone
([quick start](https://github.com/thegenlab/fun-CAD-bench#quick-start)):

```bash
funcadbench task 25 --out task-25                      # get a task; all 46: funcadbench tasks
funcadbench evaluate my-submission -o results -j 4     # writes results/results.json
```

Evaluate each submission into a directory of its own; after changing a design, use a new one.

1. Produce a design and a binding for each task, by any method, laid out as
   `tasks/task-NN/{design,binding}`.
2. Publish the designs, bindings, results and the trajectories or logs of how they were made in your
   data repository.
3. Write `metadata.yaml` (below), including what you declare about the method, and open the pull
   request with it and `results.json`.

### After you open the pull request

A check runs on it and **merges it by itself when it passes**; the entry then appears on the page within
minutes, as self-reported. It passes when the pull request

- adds new entries only (each a directory with `metadata.yaml` and `results.json`), and, if your model
  needs them, new rows in `prices.yaml` and `providers.yaml` and a new logo in `assets/providers/`;
- passes `python3 scripts/build.py --check`;
- has an `artifacts` address that opens without logging in.

If something needs fixing, the check says what in a comment on the pull request; push the fix to the same
branch and it runs again. A pull request that changes anything else (another entry, an existing price,
the scripts) waits for a maintainer.

---

## Details

### `metadata.yaml`

Both tracks:

| Field | Meaning |
|---|---|
| `name` | Display name of the model (harness track) or of the system (open track) |
| `track` | `harness` or `open` |
| `date` | `YYYY-MM` or `YYYY-MM-DD` of the run |
| `organization` | Who submits the entry: a lab, a company or your name |
| `artifacts` | `https://` address of your public data repository with the designs, bindings, results and trajectories |
| `medians` | Optional per-task medians: `active_minutes`, `tokens_millions` (do not enter a cost: see below) |
| `provider` | Optional: a key of [`providers.yaml`](providers.yaml), when the model's name does not show its provider (see "Price and logo of your model") |
| `notes` | Optional free text |

Harness track, in addition. `funcad bench report` writes these, `name` from `--name` (the model
identifier when you leave it out) and `organization` from `--organization`:

| Field | Meaning |
|---|---|
| `model` | Exact model identifier used |
| `agent` | Agent CLI that drove the model, as `bench run -a` names it: `kimi`, `codex`, `claude-code`, or your adapter's name |
| `reasoning` | Requested reasoning effort |
| `protocol` | `v1` |
| `sandbox` | Optional; `bench report` writes it. `full`; `shared-proc` for a run in a container whose `/proc` the sandbox shared; `gvisor` for the full sandbox in a gVisor kernel (a container that refuses a new `/proc`) |

Open track, in addition. These are the declarations the protocol asks for:

| Field | Meaning |
|---|---|
| `models` | List of every model used |
| `method` | How the system produces designs and bindings, or a link to its description |
| `human_involvement` | `none`, or what people did |
| `budget` | Optional: time and attempts per task, if the system limits them |

An example (harness track):

```yaml
name: My Model
organization: My Lab
model: my-model-2026-12
agent: kimi
reasoning: high

track: harness
protocol: v1
date: "2026-12-05"
artifacts: "https://huggingface.co/datasets/my-lab/funcadbench-my-model"

medians:
  active_minutes: 141.0
```

### `results.json`

```json
{
  "benchmark": "FunCADBench",
  "results": {
    "1": {"status": "not_passed"},
    "2": {"status": "passed"}
  }
}
```

Every task id from 1 to 46 must be present. `status` is `passed` or `not_passed`. A task that was
not attempted is `not_passed`.

In the harness track `bench report` also writes each task's token `usage`, per role, as the agents
reported it:

```json
"1": {"status": "passed", "usage": {
  "constructor": {"input_tokens": 17842344, "cached_input_tokens": 14754680, "cache_write_input_tokens": 0,
                  "output_tokens": 197936, "turns": 2, "turns_with_usage": 1},
  "reviewer": {"...": "the same fields"}}}
```

`input_tokens` includes cached input and cache writes; `output_tokens` includes reasoning. A turn that
ended without reporting usage (interrupted) counts in `turns` but not in the sums. The page shows the
constructor's tokens and cost, as the paper does: medians over the tasks with reported usage, the cost
estimated at the model's public API prices in [`prices.yaml`](prices.yaml). You do not enter a cost.

### Price and logo of your model

The page prices your entry and draws its provider's logo by itself when your model is already known:
[`prices.yaml`](prices.yaml) lists the API prices of most current models, and
[`providers.yaml`](providers.yaml) the logos of their providers. A row's `models` need not hold your
exact identifier: `my-model-high`, `my-model-2026-12-01` and `vendor/my-model` are priced as `my-model`.
Run `python3 scripts/build.py --check` before opening the pull request. When it prints

- `note: ... no price for model ...`, add a row for your model to `prices.yaml` in the same pull
  request: the provider's official standard rates (paid, non-batch, shortest context), the date you
  checked them and the address of the official price page. Without one the page shows no cost.
- `note: ... no provider ... matches`, either set `provider:` in `metadata.yaml` to one of the keys in
  `providers.yaml` (when your model's name does not say who made it), or add a row there and the
  provider's logo to `assets/providers/`: a single-colour SVG with `viewBox="0 0 24 24"`, drawn in
  `currentColor`, holding only shapes (the check refuses anything else). Without one the column is
  grey and has no logo.

A new row is taken as you submit it; the maintainers may correct it later from its source, which then
reprices every entry of that model.

### Your data repository

As on SWE-bench, an entry's data is published by its submitter, not by this repository. Only the
FunCADBench team's own runs (the paper's among them) keep their data in this repository's
[Releases](https://github.com/thegenlab/fun-CAD-bench-leaderboard/releases), under the same rules.

- **Public.** Anyone can download it without logging in, for as long as the entry is listed. A
  license that lets others download and evaluate it again (CC BY 4.0, for example) belongs with it.
- **Complete.** Every task's design, binding and result (a task that ended before any binding was
  delivered has its result alone); in the harness track also every agent turn and the time ledger of
  every task, as `bench submit` writes them; in the open track the trajectories or logs of
  how each design and binding were made.
- **Redacted, not cut.** `bench submit` replaces, by default, the paths of your machine (`<RUN>`,
  `<HARNESS>`, `<FUNCAD_HOME>`, `~`, `/home/<USER>`), a host name like `ip-10-0-0-5` (`<HOST>`), and text
  shaped like an API key, token, private key or e-mail address (`<REDACTED:kind>`); `redaction.json`
  counts what was replaced. Replace other names or secrets the same way if you find any. Prompts, the
  agents' thoughts and outputs, token usage and session ids stay as recorded: an entry whose
  trajectories lack them is not listed.
- **Withdrawing.** Open a pull request that removes the entry's directory, then take the data down. A
  listed entry whose data can no longer be downloaded is removed.

### How scores are checked

The evaluation program is public, so you evaluate your own designs and bindings, and the maintainers
evaluate them again: after your entry is merged, every task of your submission is evaluated again
automatically from your data repository, and the entry is then listed as evaluated. Where the maintainers have evaluated a task, their verdict is the one that
counts. Each entry shows its check level:

| Level | Meaning |
|---|---|
| Self-reported | Results reported by the submitter; no task evaluated by the maintainers |
| Spot-checked | The maintainers evaluated a sample of the tasks |
| Evaluated | The maintainers evaluated all 46 tasks |
| Team-verified | Run and evaluated by the FunCADBench team itself, the paper's runs among them |

### The rules in brief

- **Both tracks.** The task text and the test template of a task are fixed. A binding connects the
  template to your design and sets its open parameters; the values used are recorded with the
  result. Two original solids may overlap by at most 0.01 mm³ in any checked pose.
- **Harness track.** Every agent turn runs inside the harness's sandbox. Three hours of active time
  and one attempt per task. The tests are bound by the same model as the constructor, with the same
  reasoning effort, in a new session; a binding has at most 40 minutes. Each simulation has a
  300-second wall-clock limit.
- **Open track.** Any models, agents, time and number of attempts. Declared with the entry: how the
  system works, every model used, and whether and how people took part.

[PROTOCOL.md](PROTOCOL.md) is the full text.

## Citation

FunCADBench and FunCAD-Harness come from the paper *Can It Actually Work? Synthesizing Functional CAD
Mechanisms*. If you use either, please cite it:

```bibtex
@article{zhang2026funcad,
  title   = {Can It Actually Work? Synthesizing Functional CAD Mechanisms},
  author  = {Zhang, Wenqian and Huang, Yangyi and Xu, Zigeng and Liu, Weiyang and Liu, Zhen},
  journal = {arXiv preprint arXiv:2610.26861},
  year    = {2026}
}
```

## License

MIT, see [LICENSE](LICENSE). Maintainers: see [MAINTAINERS.md](MAINTAINERS.md).
