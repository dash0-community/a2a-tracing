#!/usr/bin/env bash
# Starts a Collector, runs fx_agent and trip_planner once, and writes the
# spans to outputs/traces.jsonl. A2A_OTEL_PLUGIN=off runs without a2a-sdk's
# OpenTelemetry plugin.
set -euo pipefail
cd "$(dirname "$0")/.."
# Docker, or Podman when there is no docker on the PATH. CONTAINER_CLI overrides.
CLI=${CONTAINER_CLI:-$(command -v docker || command -v podman || true)}
[[ -n "$CLI" ]] || { echo "Neither docker nor podman is on the PATH" >&2; exit 1; }
[[ -f .env ]] || { echo "Missing .env: cp .env.template .env and add ANTHROPIC_API_KEY" >&2; exit 1; }
set -a; source .env; set +a
[[ -n "${ANTHROPIC_API_KEY:-}" ]] || { echo "ANTHROPIC_API_KEY is empty in .env" >&2; exit 1; }

COLLECTOR_IMAGE=docker.io/otel/opentelemetry-collector-contrib:0.167.0
CONFIG=collector.yaml
COLLECTOR_ENV=()
if [[ -n "${DASH0_AUTH_TOKEN:-}" ]]; then
  CONFIG=collector-dash0.yaml
  COLLECTOR_ENV=(-e DASH0_AUTH_TOKEN -e DASH0_DATASET -e DASH0_ENDPOINT_OTLP_GRPC)
fi

mkdir -p outputs
: > outputs/traces.jsonl
cleanup() {
  [[ -n "${FX_PID:-}" ]] && kill "$FX_PID" 2>/dev/null || true
  "$CLI" rm -f a2a-tracing-collector >/dev/null 2>&1 || true
}
trap cleanup EXIT

"$CLI" rm -f a2a-tracing-collector >/dev/null 2>&1 || true
"$CLI" run -d --name a2a-tracing-collector -p 4317:4317 -u "$(id -u):$(id -g)" \
  ${COLLECTOR_ENV[@]+"${COLLECTOR_ENV[@]}"} \
  -v "$PWD/$CONFIG:/etc/otelcol-contrib/config.yaml:ro" -v "$PWD/outputs:/outputs" \
  "$COLLECTOR_IMAGE" >/dev/null
for _ in $(seq 30); do
  "$CLI" logs a2a-tracing-collector 2>&1 | grep -F "Everything is ready" >/dev/null && break
  sleep 1
done

export OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental,http
# Record prompts and responses as gen_ai.input.messages and
# gen_ai.output.messages on the spans. Leave this off when they can hold
# sensitive data.
export OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=${OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT:-SPAN_ONLY}
# Export batches every second, so fx_agent has sent its spans before it stops.
export OTEL_BSP_SCHEDULE_DELAY=1000
uv run --quiet python agents/fx_agent.py > outputs/fx-agent.log 2>&1 &
FX_PID=$!
for _ in $(seq 60); do
  nc -z localhost 8001 2>/dev/null && break
  sleep 1
done
# Saves the Agent Card. This request is the trace with a single GET span.
curl -s localhost:8001/.well-known/agent-card.json > outputs/agent-card.json

uv run --quiet python agents/trip_planner.py "$@"
sleep 3 # fx_agent exports its last batch

kill "$FX_PID"; wait "$FX_PID" 2>/dev/null || true; FX_PID=
sleep 3 # the Collector writes its last batch
echo
uv run --quiet python scripts/span_tree.py outputs/traces.jsonl
