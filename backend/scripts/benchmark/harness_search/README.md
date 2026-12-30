# Best of N against Harness²

Runs the same made-up requests through several ways of getting one result, on
the product's own Gateway, and grades the files with code. The rules are in
[criterion.md](criterion.md).

| File | Content |
| --- | --- |
| `h2q.py` | twelve tasks: generator, requests, reference answers, graders. Synthetic data |
| `manifest.json` | SHA-256 of `h2q.py` and the digest of every task |
| `trials/*.json` | arms, tasks, repeats, seed, model, prices, caps, approved budget |
| `gateway.yaml` | the Gateway of every arm, without secrets |
| `boot.py` | the best-of-N arm, as a small subclass of the product's loop |
| `bench.py`, `analysis.py` | run, freeze, grade, report |
| `fake_model.py` | a scripted model with a known price per call |

## Run

From `backend/`, with the project's Python:

```powershell
$env:H2_BENCH_ENV_FILE = "C:\path\to\.env"   # a file with OPENAI_API_KEY; or set that variable
python scripts/benchmark/harness_search/bench.py run pilot --work C:\h2b
python scripts/benchmark/harness_search/bench.py grade pilot --work C:\h2b
python scripts/benchmark/harness_search/bench.py report pilot --work C:\h2b --out scripts/benchmark/harness_search/results/pilot
```

- `run` needs `approved_tokens` in the trial file. It can be stopped and started
  again: finished items stay. An item that was cut off starts anew.
- `--fake` does the same with the scripted model: no network, no key, no cost.
  A call costs 1,100 tokens, so the expected totals are known.
- Every arm has its own Gateway on `127.0.0.1` from port `base_port` on, and its own
  home, database and threads below `--work`. Authentication is off there. Keep that
  path short on Windows, and outside the repository.
- Arm D takes its code from the folder in `H2_BENCH_OLD_CODE`:
  `git archive 14a67a0 backend/app backend/packages | tar -x -C C:\h2b\old`, then
  `$env:H2_BENCH_OLD_CODE = "C:\h2b\old\backend"`.

`--work` holds the texts of requests and replies (`raw/`, `frozen/`, `arms/`).
`report` writes only ids, grades, counts and settings. Commit nothing else.

## Test

```bash
python -m pytest tests/test_bench_harness_search.py -q
python scripts/benchmark/harness_search/h2q.py selftest
```
