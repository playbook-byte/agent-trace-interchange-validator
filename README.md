# Agent Trace Interchange Validator

Check trace structure and preserve supported metadata across two local profiles.

![Implemented Day 1 workflow and observed CLI result](docs/images/day1-workflow.png)

## What works today

Strict local event/span profiles, reference/cycle validation and loss-free supported-field round-trip CLI.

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

Both interchange profiles are local metadata contracts. Official OTLP, Phoenix and Langfuse export compatibility and general payload redaction require later adapters.

| Milestone | Declared scope |
| --- | --- |
| Day 1 | Strict local event/span profiles, reference/cycle validation and loss-free supported-field round-trip CLI. |
| Day 2 | Canonical trace model with typed attributes, event provenance, timestamps, supported-field registry and explicit loss reporting. |
| Day 3 | Two pinned real recorded export adapters, selected from documented OpenTelemetry/observability profiles after source review. |
| Day 4 | Thirty original traces with ordering, attributes, missing parents, cycles, unknown fields and sensitive content. Record actual field loss and latency. |
| Day 5 | Cross-profile conversion/validation walkthrough, pinned compatibility matrix, benchmark results and clean-install release candidate. |

The later rows describe planned work. Keep measured compatibility, security and performance tied to the exact code and fixtures used.

## Contributing and security

Read [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md) and [SECURITY.md](SECURITY.md). A useful contribution includes a reproducible input, expected result and regression check. Use original synthetic data or record the source and license of any reused fixture.

## Related work and provenance

The entry source, examples and diagram were newly authored for this project. These projects inform the proposed integration and comparison scope.

- [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- [Phoenix](https://github.com/Arize-ai/phoenix)
- [Langfuse](https://github.com/langfuse/langfuse)

## License

Apache-2.0. See [LICENSE](LICENSE).
