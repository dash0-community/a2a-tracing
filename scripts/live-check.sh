#!/usr/bin/env bash
# Checks the spans of the last run (outputs/traces.jsonl) against the GenAI
# semantic conventions v0.1.0 with Weaver live-check, and writes the report to
# outputs/live-check/live_check.json.
set -euo pipefail
cd "$(dirname "$0")/.."
# Docker, or Podman when there is no docker on the PATH. CONTAINER_CLI overrides.
CLI=${CONTAINER_CLI:-$(command -v docker || command -v podman || true)}
[[ -n "$CLI" ]] || { echo "Neither docker nor podman is on the PATH" >&2; exit 1; }
WEAVER_IMAGE=docker.io/otel/weaver:v0.29.0
COLLECTOR_IMAGE=docker.io/otel/opentelemetry-collector-contrib:0.167.0
REGISTRY='https://github.com/open-telemetry/semantic-conventions-genai.git@v0.1.0[model]'
P=a2a-tracing-live-check

[[ -s outputs/traces.jsonl ]] || { echo "No outputs/traces.jsonl: run scripts/run.sh first" >&2; exit 1; }
cleanup() { "$CLI" rm -f "$P-weaver" "$P-replay" >/dev/null 2>&1 || true; "$CLI" network rm "$P" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup
"$CLI" network create "$P" >/dev/null
mkdir -p outputs/live-check
rm -f outputs/live-check/live_check.json

echo "Starting live-check (fetches the registry from GitHub)"
"$CLI" run -d --name "$P-weaver" --network "$P" --network-alias weaver \
  -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/work" -w /work "$WEAVER_IMAGE" \
  registry live-check -r "$REGISTRY" --v2 --otlp-grpc-address 0.0.0.0 \
  --inactivity-timeout 10 --format json --output outputs/live-check >/dev/null
for _ in $(seq 180); do
  "$CLI" logs "$P-weaver" 2>&1 | grep -F "OTLP gRPC listener started" >/dev/null && break
  [[ "$("$CLI" inspect -f '{{.State.Running}}' "$P-weaver")" == true ]] || { "$CLI" logs "$P-weaver" >&2; exit 1; }
  sleep 1
done

"$CLI" run -d --name "$P-replay" --network "$P" -u "$(id -u):$(id -g)" \
  -v "$PWD/outputs:/outputs:ro" -v "$PWD/replay-collector.yaml:/etc/otelcol-contrib/config.yaml:ro" \
  "$COLLECTOR_IMAGE" >/dev/null
"$CLI" wait "$P-weaver" >/dev/null

uv run --quiet python scripts/findings.py outputs/live-check/live_check.json
