# OTLP/HTTP JSON recording subset

Select `otlp-http-json-2026-12-09-v1` with the usual schema-2 recording envelope. Run `python -m agent_trace_interchange --input examples/day6.json`. The fixture is an authored wire-encoding conversion of our synthetic SDK fixture, not a captured HTTP request or live collector acceptance result.

The [OTLP JSON encoding specification](https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding), reviewed 2026-12-09, specifies case-insensitive hex trace/span IDs and integer enums; int64 fields accept exact numeric or decimal-string decoding. This selector translates those known paths into the established typed decoder. SDK MessageToDict base64 IDs/string enums remain a separate unchanged selector. Wrong encoding and booleans used as enums are malformed input.

Supported kinds are 1–5; unsupported/unspecified kind 0 is rejected. Signed int64 attributes support both representations, timestamps retain this tool's existing nonnegative signed-63-bit bound, not the full unsigned fixed64 range. Parent IDs can be absent/empty; nonempty IDs must be fixed-width and nonzero. Closed parent graphs, monotonic parent starts and nonnegative durations remain required. Events, links and unsupported fields remain explicit losses. Unlike a general OTLP receiver, this diagnostic tool fails on reported losses rather than silently ignoring unknown fields.

This adds one offline wire subset; `official_export_adapters: 2` still counts the two actual SDK capture formats, not three official upstream integrations. No HTTP listener, provider calls, live collector acceptance or upstream endorsement is claimed.
