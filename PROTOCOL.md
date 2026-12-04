# FunCADBench protocol v1

FunCADBench has 46 mechanism-design tasks. Each task gives a written request for a
mechanism. A task passes when the delivered CAD mechanism passes the task's
functional tests in physics simulation.

The benchmark and the harness are separate:

- **The benchmark** is the 46 tasks, their test templates and the evaluation
  program. The evaluation program takes a design and a binding and returns a
  verdict. It calls no model.
- **FunCAD-Harness** is one way to produce a design and a binding: it drives a
  coding agent through construction, binding and revision inside a sandbox.

There are two tracks. Both are scored by the same evaluation program.

| | Harness track | Open track |
|---|---|---|
| What is compared | Models, with everything else fixed | Complete systems |
| How designs are made | FunCAD-Harness drives the submitter's model and agent CLI | Any method |
| Limits | Fixed by this protocol | None, but the method is declared |

## Common to both tracks

- **Task text.** Each task has one registered English request.
- **Functional tests.** Each task has one test template. It states what is operated,
  what is measured and what must hold. A submission cannot edit it.
- **Binding.** A template is generic. Before it can run it is bound to the design
  at hand: which part is the input, where the force is applied, which signals are
  read, and the values of the template's parameters.
- **Verdict.** The evaluation program simulates the delivered geometry and decides
  pass or fail from the measurements. No model judges the outcome.
- **Geometry.** Two original solids may overlap by at most 1e-11 m3 (0.01 mm3) in
  any checked pose.
- **Score.** The number of tasks passed, out of 46.
- **Parameters.** A template leaves its durations, loads and tolerances open. The
  binding sets them for the design at hand, and the values used are recorded with
  the result. Numbers stated in the task text, such as a 27:1 reduction, are
  requirements of the task and are not parameters.

## Harness track

The run uses the release FunCAD-Harness unchanged. The submitter chooses the model
and the agent CLI that drives it. Everything else is fixed.

- **Sandbox.** Every agent turn and every program the agent writes runs inside the
  harness sandbox. The harness refuses to run a benchmark task without it. In the
  sandbox an agent sees only the files of its own task, cannot change the harness
  or the results, and reaches no network address except the model endpoint.
  In a container that refuses the sandbox a `/proc` of its own, the sandbox shares
  the container's: files and network are isolated in the same way, but the names
  and command lines of the container's processes can be read by the agent. Such a
  run is valid and is marked `sandbox: shared-proc` in its entry. Where it can, setup
  instead runs the installation in a gVisor kernel of its own, inside which the
  sandbox is the full one; sandbox starts take longer there, the time limits are the
  same, and the entry is marked `sandbox: gvisor`.
- **Budget.** Three hours of active time per task, and one attempt per task. A task
  that uses its whole budget without passing is a failure and is not run again.
- **Reviewer.** The binding is written by a reviewer: the same model as the
  constructor, with the same reasoning effort, in a new session that has not seen
  the construction. The run does not choose this.
- **Binding limit.** One binding has at most 40 minutes. The limit is final: a
  binding that is not delivered in time gives no verdict for that evaluation.
  Binding time counts toward the three hours.
- **Simulation limit.** Each formal simulation has a 300-second wall-clock limit
  during the run.
- **Result.** The last evaluation inside the run is the task's result. There is no
  separate final evaluation after the run.

Active time is the union of the observed working intervals of a run, so
overlapping activity counts once. It includes the constructor's turns with their
tool use and trial simulations, every binding turn of the reviewer, and the formal
simulations and geometry audits. It excludes idle time between invocations,
provider waits and outages, environment setup, and human intervention that is
recorded as such.

The constructor may propose parameter values, and the reviewer implements them;
choosing workable test conditions for a design is part of the task, as it was in
the paper's runs.

## Open track

A submission is, for each task, a design and a binding. How they were made is up
to the submitter: any model or models, any agent or pipeline, any time and number
of attempts, with or without the harness. The binding may be written by any means.

What the submitter must declare, truthfully:

- the system and how it works, or a link to its description;
- every model used;
- whether people took part in producing the designs or bindings, and what they did;
- the time and number of attempts per task, if the system limits them.

The trajectories or logs of how each design and binding were produced are part of
the submission.

## What a submission contains

For each task: the delivered design (CAD source and STEP assembly), the binding
with its parameter sources, and the evaluation result. Harness-track submissions
also carry the time ledger, the complete agent trajectories of the constructor
and of every binding turn, and the token usage the agents reported; open-track submissions carry the trajectories or logs
their system produces. `README.md` gives the entry format on this leaderboard.

The submitter publishes the submission in a public data repository of their own; the leaderboard
links to it and keeps no copy. The maintainers' own runs are the exception: their data is in the
leaderboard repository's Releases. It stays downloadable without logging in for as long as the entry is
listed. Paths, host names, personal names, credentials and e-mail addresses may be replaced by
placeholders (`bench submit` does so by default and records it in `redaction.json`); prompts, the
agents' thoughts and outputs, token usage and session ids may not be removed or altered.

## How scores are checked

The evaluation program is public, so a submitter can evaluate their own designs
and bindings, and the maintainers can evaluate them again. A replay by the
maintainers does not apply the 300-second simulation limit of the harness track:
that limit belongs to the run.

The leaderboard works in one of two modes, set in `config.yaml`:

| Mode | Who evaluates | What is listed |
|---|---|---|
| `self-report` | The submitter runs the evaluation program and reports the results with the artifacts. The maintainers evaluate a sample of tasks again. | Every well-formed entry |
| `official` | The maintainers run the evaluation program on every submitted design and binding. | Only entries the maintainers have evaluated in full |

In both modes, where the maintainers have evaluated a task, their verdict is the
one that counts. Each entry shows its check level:

| Level | Meaning |
|---|---|
| `self-reported` | Results reported by the submitter; no task evaluated by the maintainers |
| `spot-checked` | The maintainers evaluated a sample of the tasks |
| `evaluated` | The maintainers evaluated all 46 tasks |
| `team` | Run and evaluated by the maintainers themselves (the FunCADBench team), the paper's runs among them |

## Entries from the paper

The four entries dated 2026-09 are the paper's runs with FunCAD-Harness. They
differ from the harness track of protocol v1 in two ways: the tests were bound by
a fixed reviewer (GPT-6 Astra, medium reasoning) for every constructor, and the
final designs went through one more batch evaluation by that reviewer model. They
are listed in the harness track with protocol `paper`.
