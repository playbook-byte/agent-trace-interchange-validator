# Agent Trace Interchange Validator

A local fixture entry point for cross-export semantic-loss reports for common agent trace formats.

## Current scope

Strict local event/span profiles, reference/cycle validation and loss-free supported-field round-trip CLI.

Day 1 supports two tiny local metadata profiles. OTLP, Phoenix and Langfuse export compatibility, payload redaction and official GenAI semantic validation require the later adapters.

## Run from source

Python 3.10 or later is required. The fixture command uses the standard library.

```bash
PYTHONPATH=src python3 -m agent_trace_interchange --input examples/sample.json
PYTHONPATH=src python3 -m agent_trace_interchange --input examples/sample.json --output reports/sample.json
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

An installed package also exposes `agent-trace-interchange-validator --input examples/sample.json`. Package installation uses the declared setuptools build backend.

The CLI returns 0 for a passed supported evaluation, 1 for a completed evaluation with a failed check, and 2 for invalid input or output failure. JSON reports are deterministic for the same input. An output file is replaced atomically after evaluation. Existing output is retained on input-validation failure. Input and output paths must differ.

## Input and interpretation

A strict local event metadata profile with id, parent_id and name. The Day 1 interchange format is explicitly local.

The included fixture is original synthetic data. Keep real credentials, private traces and employer source outside public examples. The current local profile and supported behavior are defined by the source and regression tests. The version is a development checkpoint.

## Provenance and related work

Source and examples in this entry point were newly authored for this project. Existing projects inform the comparison and proposed integration scope. Their license obligations apply to any later reused source or fixtures.

- [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- [Phoenix](https://github.com/Arize-ai/phoenix)
- [Langfuse](https://github.com/langfuse/langfuse)

## License

Apache-2.0. See LICENSE.
