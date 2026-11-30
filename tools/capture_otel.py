"""Capture two real SDK exporters for fixed, original synthetic ReadableSpans.

Install tools/requirements-otel.txt in a separate environment before running.
There is no collector, credentials, network traffic or timing nondeterminism.
"""

import hashlib
import io
import json
from importlib.metadata import version
from pathlib import Path

from google.protobuf.json_format import MessageToDict
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import ConsoleSpanExporter
from opentelemetry.sdk.util.instrumentation import InstrumentationScope
from opentelemetry.trace import SpanContext, SpanKind, Status, StatusCode, TraceFlags, TraceState

ROOT = Path(__file__).resolve().parents[1]


def capture():
    """Generate deterministic exporter recordings with a root and a tool child."""
    pins = {
        p: version(p)
        for p in [
            "opentelemetry-sdk",
            "opentelemetry-proto",
            "opentelemetry-exporter-otlp-proto-common",
            "protobuf",
        ]
    }
    if any(pins[p] != "1.27.0" for p in pins if p != "protobuf") or pins["protobuf"] != "4.25.9":
        raise ValueError("install exact capture dependency pins")
    resource = Resource({"service.name": "synthetic-agent"})
    scope = InstrumentationScope("playbook.synthetic", "1.0.0")

    def context(span):
        return SpanContext(
            0x1234567890ABCDEF1234567890ABCDEF, span, False, TraceFlags(1), TraceState()
        )

    spans = [
        ReadableSpan(
            name="agent.run",
            context=context(1),
            parent=None,
            resource=resource,
            attributes={"agent.step": 0, "success": True},
            kind=SpanKind.INTERNAL,
            status=Status(StatusCode.OK),
            start_time=1700000000000000000,
            end_time=1700000000002000000,
            instrumentation_scope=scope,
        ),
        ReadableSpan(
            name="tool.lookup",
            context=context(2),
            parent=context(1),
            resource=resource,
            attributes={"tool.name": "lookup", "tags": ("offline", "synthetic")},
            kind=SpanKind.CLIENT,
            status=Status(StatusCode.ERROR, "synthetic timeout"),
            start_time=1700000000000500000,
            end_time=1700000000001000000,
            instrumentation_scope=scope,
        ),
    ]
    stream = io.StringIO()
    exporter = ConsoleSpanExporter(out=stream)
    exporter.export(spans)
    decoder = json.JSONDecoder()
    text = stream.getvalue()
    console = []
    while text.strip():
        row, end = decoder.raw_decode(text.lstrip())
        console.append(row)
        text = text.lstrip()[end:]
    otlp = MessageToDict(encode_spans(spans))
    rows = [
        ("day3-console", "otel-python-console-1.27.0-v1", console),
        ("day3-otlp", "otel-python-otlp-protobuf-json-1.27.0-v1", otlp),
    ]
    manifest = {
        "capture_dependencies": pins,
        "source": "actual local SDK exporters over original synthetic spans",
        "network_calls": 0,
        "fixtures": {},
    }
    for name, profile, recording in rows:
        path = ROOT / "examples" / (name + ".json")
        payload = {"schema_version": 2, "adapter_profile": profile, "recording": recording}
        data = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode()
        path.write_bytes(data)
        manifest["fixtures"][path.name] = hashlib.sha256(data).hexdigest()
    (ROOT / "examples/capture-provenance.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    capture()
