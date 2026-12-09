# Agent Trace Interchange Validator

Check trace structure and preserve supported metadata across two local profiles.

![Implemented Day 1 workflow and observed CLI result](docs/images/day1-workflow.png)

## What works today

Versioned canonical events with typed attributes, timestamps, provenance, supported-field registry and explicit conversion-loss reporting. The original strict metadata profiles remain supported.

This development checkpoint provides a local input-to-report workflow, original fixtures, positive and negative regressions, package installation and CI. Python 3.10+ is required. The runtime uses the Python standard library.

## Quick start

```bash
git clone https://github.com/playbook-byte/agent-trace-interchange-validator.git
cd agent-trace-interchange-validator
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
agent-trace-interchange-validator --input examples/sample.json
```

Windows users can activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell. The installed CLI arguments are the same.

For source development, use the supported source entry point.

```bash
PYTHONPATH=src python3 -m agent_trace_interchange --input examples/sample.json
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## End-to-end example

The original sample input is [examples/sample.json](examples/sample.json).

```json
{
  "events": [
    {
      "id": "root",
      "parent_id": null,
      "name": "agent.run"
    },
    {
      "id": "child",
      "parent_id": "root",
      "name": "tool.call"
    }
  ]
}
```

The observed result is also saved in [examples/expected.json](examples/expected.json).

```json
{
  "events": 2,
  "official_export_adapters": 0,
  "passed": true,
  "profile": "local-trace-interchange-v1",
  "round_trip_equal": true
}
```

Write the same report to a local output file.

```bash
agent-trace-interchange-validator --input examples/sample.json --output reports/sample.json
```

Output replacement is atomic after successful evaluation and serialization. Invalid input preserves an existing report. Input and output paths must differ. The JSON reader rejects duplicate object keys and nonfinite numbers, including numeric exponent overflow.

## Failure example

[examples/negative.json](examples/negative.json) contains an original deliberate failure case. A dangling parent reference is rejected. The expected process exit code is **2**.

```bash
agent-trace-interchange-validator --input examples/negative.json
```

| Exit code | Meaning |
| --- | --- |
| 0 | The supported evaluation completed and passed. |
| 1 | The evaluation completed with a failed check. |
| 2 | Input/profile validation or file output failed. |

## Architecture

```mermaid
flowchart LR
    A[Original JSON fixture] --> B[Strict profile validation]
    B --> C[Deterministic evaluator]
    C --> D[Expected outcome checks]
    D --> E[JSON report and exit code]
```

`core.py` implements the local evaluation, and `cli.py` handles decoding, files and process status. The tests exercise the normal CLI as well as domain-specific failures. The README image was rendered from the sample command output for this checkpoint.

## Verification

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python -m pip wheel --no-deps --wheel-dir dist .
```

The CI matrix runs Python 3.10 and 3.12, the regression suite, source example and installed console command. Local verification records the actual interpreter used. Larger fixture corpora and compatibility results will be reported with their versions and denominators when implemented.

## Supported scope and next milestones

The original two interchange profiles are local metadata contracts. Day 3 adds recorded OpenTelemetry SDK console and protobuf-JSON export subsets. OTLP/HTTP JSON wire format, Phoenix, Langfuse and general payload redaction remain unsupported.

| Milestone | Declared scope |
| --- | --- |
| Day 1 | Strict local event/span profiles, reference/cycle validation and loss-free supported-field round-trip CLI. |
| Day 2 | Canonical trace model with typed attributes, event provenance, timestamps, supported-field registry and explicit loss reporting. |
| Day 3 | Two pinned real recorded export adapters, selected from documented OpenTelemetry/observability profiles after source review. |
| Day 4 | Thirty original traces with ordering, attributes, missing parents, cycles, unknown fields and sensitive content. Record actual field loss and latency. |
| Day 5 | Cross-profile conversion/validation walkthrough, pinned compatibility matrix, benchmark results and clean-install release candidate. |

Days 1–5 are implemented within the pinned offline profiles documented below. Version 0.5.0rc2 is a release candidate; read the acceptance walkthrough and known limits. Keep measured compatibility, security and performance tied to the exact code and fixtures used.

## Contributing and security

Read [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md) and [SECURITY.md](SECURITY.md). A useful contribution includes a reproducible input, expected result and regression check. Use original synthetic data or record the source and license of any reused fixture.

## Related work and provenance

The entry source, examples and diagram were newly authored for this project. These projects inform the proposed integration and comparison scope.

- [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- [Phoenix](https://github.com/Arize-ai/phoenix)
- [Langfuse](https://github.com/langfuse/langfuse)

## License

Apache-2.0. See [LICENSE](LICENSE).

## Day 2 canonical trace model

```bash
agent-trace-interchange-validator --input examples/day2.json
python -m pip install -r requirements-dev.txt
python -m ruff format --check .
python -m ruff check .
PYTHONPATH=src python -m unittest discover -s tests -v
```

Select `schema_version: 2` with `events` and optional `target`. Every event requires
`id`, `parent_id`, `name`, `timestamp_ns`, `attributes` and `provenance`. IDs are
local bounded identifiers, not official OTLP identifiers. Timestamps are integer
nanosecond points in one clock domain: booleans, negatives, overflow and a child
preceding its parent are rejected. Reordered source records are accepted;
missing parents and cycles are rejected. At most 2,000 events are supported.

`model.FIELD_REGISTRY` and `ATTRIBUTE_REGISTRY` define supported fields and exact
attribute types. Registered strings, nonnegative integers/numbers, booleans and
string arrays are preserved; empty arrays retain their type. Booleans are not
coerced into numbers. Provenance requires `source_profile` (`synthetic-v2` or
`recorded-v2`) and `record_id`. No official provider/export profile is implied.

`canonical-v2` retains all supported metadata. `legacy-spans-v1` deliberately
projects to three metadata fields and emits one loss record for each omitted
timestamp, provenance and nonempty attribute map. Unsupported event fields and
attribute names are explicitly reported by source index without echoing unknown
dynamic keys or values. Invalid types in a registered field are input errors,
not silent coercions or losses.

The report contains `converted`, `losses`, `loss_count`, `round_trip_equal` and
the supported registries. Equality covers the supported canonical model; any
recorded loss still makes `passed: false` and returns exit 1. Unsupported targets
or malformed canonical events return 2. The original fixture retains two events
with zero loss; the legacy projection records six losses. See
[expected output](examples/day2.expected.json).

Converted supported attributes and operation names retain their values. This
is a local conversion tool, not a general trace-redaction service. Do not publish
private trace output. Unknown-field diagnostic masking does not anonymize the
rest of a trace. CLI JSON is capped at 2 MiB. Official OTLP/Phoenix/Langfuse adapters
and cross-clock timestamp reconciliation remain unsupported.

## Day 3 — actual recorded SDK exports

Two pinned OpenTelemetry SDK 1.27.0 exporter recordings now normalize through the CLI. Run `agent-trace-interchange-validator --input examples/day3-console.json` or `examples/day3-otlp.json`. Read [encoding distinctions, provenance and field-loss limits](docs/adapter-profiles.md); protobuf JSON is not OTLP/HTTP JSON.

## Day 4 — labelled corpus and measured results

Run `agent-trace-interchange-validator --input examples/day4.json` for the deterministic corpus report. 30 labelled suite cases matched their status and report checks in the observed run. Read [method, baseline, denominators and limitations](docs/day4-benchmarks.md), [sanitized corpus](examples/day4.json), [deterministic expected report](examples/day4.expected.json) and [measured local results](benchmarks/day4-results.json).

`PYTHONPATH=src python tools/run_benchmark.py --timing` reproduces descriptive per-case latency. A corpus pass includes correctly rejected negative/invalid cases; it does not mean every underlying operation succeeded. Inputs are original synthetic fixtures. No live-provider probes or production-performance claims are included.

## Day 5 — original release-candidate walkthrough

Follow the [clean-clone, install, negative/recovery and packaging walkthrough](docs/release-candidate.md). The [fixture manifest](release/fixture-manifest.json), [profile matrix](release/profile-matrix.json) and [provenance record](release/provenance.json) define this candidate. `python tools/release_manifest.py` checks inventory; `python tools/check_release.py` builds and exercises both source-wheel and sdist-wheel installs. Private vulnerability reporting is configured in [SECURITY.md](SECURITY.md).

## Day 6 — 0.5.0rc2 maintenance candidate

Bounded OTLP/HTTP JSON wire profile. Read the [profile contract, examples, failure semantics and limits](docs/day6-maintenance.md). This is a compatible maintenance milestone after the completed five-day offline scope. Existing `v0.5.0rc1` tags remain immutable. Run the full regression suite and `python tools/check_release.py` to verify fresh source-wheel and sdist-wheel installs, including Day 6 behavior.
