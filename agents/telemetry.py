"""OpenTelemetry setup shared by both agents."""

import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def setup(service_name: str) -> TracerProvider:
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)

    # Outgoing HTTP spans, and the traceparent header on every request.
    HTTPXClientInstrumentor().instrument()

    if os.getenv("A2A_OTEL_PLUGIN", "on") == "on":
        # a2a-sdk's OpenTelemetry plugin. Register it before any A2A client
        # or request handler is created.
        from a2a import plugins
        from a2a.plugins.otel import OpenTelemetryPlugin

        plugins.set_global(plugins.sequential(OpenTelemetryPlugin()))

    return provider
