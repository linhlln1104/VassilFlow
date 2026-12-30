# Rules of the measurement

Written before any paid run of these trials. A trial's `manifest.json` freezes
the plan, the order and a hash of the code; `bench.py` refuses to go on when one
of them changed, and adds nothing after grading.

## Question

A user sends one request and gets one result. Is the result of Harness² better
than what plain runs and a blind choice give, and what does each cost?

## Arms

| Arm | What runs | Counted |
| --- | --- | --- |
| A, best of 4 | four runs of the unmodified agent on four clean copies, one anonymous choice among the whole ones | all five |
| B, Harness² as published, `k = 1` | base, INV, DOM, composition, final; the final is delivered by rule | four runs, three sessions; the reflection apart |
| C, optimized | the profile and mode that the pilot picked; the trial file names what is left out | every run and session |
| D, before the changes | commit `14a67a0`, from a copy of its files, `k = 1` | as B |

All arms use one Gateway configuration (`gateway.yaml`): the same model, effort,
file tools, limits and an empty library, without a shell or a web tool. A and C use the same
selector session, evidence and host checks, because A runs inside the product's own
loop (`boot.py`). B keeps the published wording.

## Tasks

`h2q.py` generates made-up requests and files, and grades with code from 0 to
100. It never enters a thread.

- **Evaluation**: `audit`, `proof`, `payroll`, `rota`, `bills`. Three plain runs
  each, in an earlier calibration, gave means of 73.7, 70.2, 26.8, 25.2 and 79.7.
- **Development**: `recon`, `incident`, `bom`, `tariff`, `bugfix`, `config`,
  `actions`. Only these may be used to choose the settings of C or a cap.

The five evaluation tasks were seen before: an earlier version was measured on
them, and its failures led to changes. A better score of C on them therefore shows
less than one on new tasks would.

## The pilot

One repeat of two development tasks, for the settings of C and for the cost. The
rule was written while it ran, before any grade: the optimized setting with the highest mean
score is taken; among those within 5 points of it, the one with the fewest tokens. Two
results per setting cannot show which is really better. The pilot is never pooled
with the main trial.

It ran as `pilot` (`bom`) and `pilot-recon` (`recon`), because the first stopped at its
budget. Means: focused `k = 1` 87.3, focused `k = 2` 90.95, parallel `k = 1` 89.45. All
are within 5 points, so C is the cheapest, focused with `k = 1`.

It also showed two faults of the product, repaired before the main trial and for every
arm: an answer "BLOCKED" without any file passed as a whole result, because the files
stood in a list below the folder's name; and a checkpoint write gave up after 5 s on a
locked database, which ended two runs while test suites ran beside the pilot. The new
reading of the request was written for `recon`; it was then tried on all twelve requests,
so also on the five evaluation ones, without running or grading any.

## Order and repeats

One block is one task and one repeat with every arm. The seed draws the order of the
blocks and of the arms. The arms of a block run at the same time, so load and
the provider's cache treat them alike. Only whole blocks count. A trial stops
before a block that could pass the approved tokens; it never drops one arm.

## What counts

- **Score**: the grade of the files that the arm offers. An arm that offers
  nothing gets 0, whatever its copies hold.
- **Whole result**: the arm offered something. **Passed**: at least 80 points.
- **Tokens**: the host's own total over every run that the request caused, failed
  and cancelled ones and repeats included. The ledger per call is compared with it.
  `to result` leaves out the reflection only.
- **Infrastructure error**: no run of the agent in the item did any work and
  nothing was offered. Such an item is void and is repeated once, in every arm by the same
  rule, before any score exists. Its tokens are reported. Every other failure
  counts as it is.
- The best run known after grading is a theoretical bound. Nobody could pick it.

## Decision

The mean over tasks of the difference between two arms, with an exact
permutation of the two arms within each task, one-sided in each direction.

- **better**: at least +5 points and p at most 0.05.
- **worse**: at most −5 points and p at most 0.05.
- **no difference shown**: everything else. That is no proof that there is none.

The 95 % interval draws tasks first and then repeats. Five tasks with three
repeats are five kinds of work, not fifteen. One repeat is a probe: the smallest
possible p is then 1/32.

Comparisons, in this order: C with A, B with A, C with B, then those with D.

## Same cap

Every request gets the same number of tokens, set from the pilot. A splits it into five equal
shares. What an arm finished when the cap came stays a copy, but an arm that offers nothing by
then gets 0. A capped run is reported as capped, never as a full one.
