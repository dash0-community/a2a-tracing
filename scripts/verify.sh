#!/usr/bin/env bash
# Runs the example with and without a2a-sdk's OpenTelemetry plugin, live-checks
# the plugin run against the GenAI semantic conventions v0.1.0, and asserts
# every outcome the guide states. Needs ANTHROPIC_API_KEY in .env.
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p outputs/verify
status=0
step() { echo; echo "== $1"; }

step "Run with the plugin"
scripts/run.sh > outputs/verify/plugin.log 2>&1 || { tail -20 outputs/verify/plugin.log; exit 1; }
cp outputs/traces.jsonl outputs/verify/plugin.jsonl
cp outputs/agent-card.json outputs/verify/agent-card.json
uv run --quiet python scripts/check_traces.py plugin outputs/verify/plugin.jsonl outputs/verify/agent-card.json || status=1

step "Live-check the plugin run"
scripts/live-check.sh > outputs/verify/live-check.log 2>&1 || { tail -20 outputs/verify/live-check.log; exit 1; }
uv run --quiet python scripts/check_traces.py live-check outputs/live-check/live_check.json || status=1

step "Run without the plugin"
A2A_OTEL_PLUGIN=off scripts/run.sh > outputs/verify/no-plugin.log 2>&1 || { tail -20 outputs/verify/no-plugin.log; exit 1; }
cp outputs/traces.jsonl outputs/verify/no-plugin.jsonl
uv run --quiet python scripts/check_traces.py no-plugin outputs/verify/no-plugin.jsonl || status=1

echo
if [[ $status == 0 ]]; then echo "All checks passed."; else echo "Some checks failed."; fi
exit $status
