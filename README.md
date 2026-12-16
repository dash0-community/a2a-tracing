<p align="center">
  <a href="https://www.dash0.com/?utm_source=github&utm_medium=demo-repo&utm_campaign=a2a-tracing">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/dash0-logo-dark.svg">
      <img alt="Dash0" src=".github/assets/dash0-logo-light.svg" height="32">
    </picture>
  </a>
</p>

# Tracing A2A agents with OpenTelemetry

The companion project for Dash0's guide
[Tracing A2A Agents with OpenTelemetry](https://www.dash0.com/guides/tracing-a2a-agents-with-opentelemetry?utm_source=github&utm_medium=demo-repo&utm_campaign=a2a-tracing).
Two [Google ADK](https://google.github.io/adk-docs/) agents talk over the
[Agent2Agent protocol (A2A)](https://a2a-protocol.org/latest/specification/):
`trip_planner` hands currency questions to `fx_agent`. Tracing comes from ADK,
the Anthropic SDK, the httpx and ASGI instrumentations, and the
[OpenTelemetry plugin](https://github.com/a2aproject/a2a-python/tree/main/src/a2a/plugins/otel)
that a2a-sdk added in 1.4.0, which implements the
[A2A semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/a2a.md)
from the GenAI semantic conventions v0.1.0. The example writes no span and no
attribute of its own.

<!-- demo:start -->

```text
trip_planner  --A2A SendStreamingMessage-->  fx_agent  --tool-->  get_exchange_rate
(ADK)                                        (ADK, port 8001)
```

The exchange rates are a fixed table in `agents/fx_agent.py`, not real rates.

## Versions

| Component | Version |
|---|---|
| `google-adk` | 2.16.1 |
| `a2a-sdk` (`http-server` and `telemetry` extras) | 1.4.1 |
| `anthropic` | 2.21.0 |
| `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-grpc` | 1.45.2 (google-adk 2.16.1 allows up to 1.45.2) |
| `opentelemetry-instrumentation-httpx`, `opentelemetry-instrumentation-asgi` | 0.66b2 |
| OpenTelemetry Collector (`otel/opentelemetry-collector-contrib`) | 0.167.0 |
| OpenTelemetry Weaver (`otel/weaver`) | 0.29.0 |
| GenAI semantic conventions | v0.1.0 |
| Model | `claude-haiku-5-5` |

## Prerequisites

- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Docker or Podman. The scripts use `docker`, or `podman` when there is no `docker` on the PATH. Set `CONTAINER_CLI=podman` to pick Podman when you have both.
- An [Anthropic API key](https://console.anthropic.com/) (required: both agents run on `claude-haiku-5-5`)
- Free local ports 4317 and 8001

## Run it

```bash
git clone https://github.com/dash0-community/a2a-tracing.git
cd a2a-tracing
cp .env.template .env   # then set ANTHROPIC_API_KEY
./scripts/run.sh
```

`run.sh` starts a Collector, starts `fx_agent`, asks `trip_planner` how many
Danish kroner 500 euros buy, and prints the spans of the run as a tree. The
spans are also in `outputs/traces.jsonl`, and the Agent Card in
`outputs/agent-card.json`. `A2A_OTEL_PLUGIN=off ./scripts/run.sh` runs the
same request without a2a-sdk's plugin.

`run.sh` turns on message capture
(`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=SPAN_ONLY`), so ADK's
model call spans carry the prompts and responses as `gen_ai.input.messages`
and `gen_ai.output.messages`. Set the variable to `NO_CONTENT` to leave them
out.

To check the last run against the GenAI semantic conventions v0.1.0 with
[Weaver live-check](https://github.com/open-telemetry/weaver):

```bash
./scripts/live-check.sh
```

To run everything and assert every outcome the guide states:

```bash
./scripts/verify.sh
```

A verify run makes two runs, each with three small calls to `claude-haiku-5-5`, so it needs `ANTHROPIC_API_KEY` in `.env`.

## What's inside

| Path | What it is |
|---|---|
| `agents/telemetry.py` | OpenTelemetry setup for both agents, and the one line that registers a2a-sdk's plugin |
| `agents/fx_agent.py` | The remote agent, served over A2A by ADK's `to_a2a` |
| `agents/trip_planner.py` | The calling agent, which reaches `fx_agent` through ADK's `RemoteA2aAgent` |
| `collector.yaml` | Collector config: debug exporter, and a file exporter for `outputs/traces.jsonl` |
| `collector-dash0.yaml` | The same plus Dash0 |
| `.weaver.toml`, `replay-collector.yaml` | Live-check configuration, and the Collector config that replays the spans into it |
| `scripts/run.sh` | One run of both agents |
| `scripts/live-check.sh` | Live-checks the last run |
| `scripts/span_tree.py`, `scripts/findings.py` | Print the spans as trees and the live-check findings per span |
| `scripts/check_traces.py`, `scripts/verify.sh` | The guide's claims as assertions |

## Send it to Dash0

Set `DASH0_AUTH_TOKEN`, `DASH0_DATASET` and `DASH0_ENDPOINT_OTLP_GRPC` in
`.env` and run `./scripts/run.sh` again. The Collector then uses
`collector-dash0.yaml` and sends the same spans to
[Dash0](https://www.dash0.com/?utm_source=github&utm_medium=demo-repo&utm_campaign=a2a-tracing).

No Dash0 account yet?
[Start a free trial](https://www.dash0.com/sign-up?utm_source=github&utm_medium=demo-repo&utm_campaign=a2a-tracing).

## Clean up

`run.sh` and `live-check.sh` remove their containers when they finish. Delete
`outputs/` and `.venv/` to remove the rest.

<!-- demo:end -->

## About Dash0

[Dash0](https://www.dash0.com/?utm_source=github&utm_medium=demo-repo&utm_campaign=a2a-tracing)
is OpenTelemetry-native observability that closes the loop between the code
you ship and how it runs in production. You see logs, metrics and traces
together, find what broke and why, and take the fix back to your code, all
from the same signals.

Find more hands-on guides at
[dash0.com/guides](https://www.dash0.com/guides?utm_source=github&utm_medium=demo-repo&utm_campaign=a2a-tracing).

## License

Apache-2.0. See [LICENSE](LICENSE).
