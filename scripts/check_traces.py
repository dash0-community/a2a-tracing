"""Asserts what the guide says about the spans of one run.

    check_traces.py plugin outputs/traces.jsonl outputs/agent-card.json
    check_traces.py no-plugin outputs/traces.jsonl
    check_traces.py live-check outputs/live-check/live_check.json
"""

import json
import sys
from urllib.parse import urlparse

from findings import collect
from span_tree import load

failures = 0


def check(ok, what):
    global failures
    print(f"  {'ok  ' if ok else 'FAIL'}  {what}")
    if not ok:
        failures += 1


def conversation(spans):
    """The spans of the trace that holds the planner's workflow."""
    root = next(s for s in spans if s["name"] == "invoke_workflow trip_planner")
    return [s for s in spans if s["trace"] == root["trace"]]


def by_id(spans):
    return {s["id"]: s for s in spans}


def one(spans, name, kind, service):
    found = [s for s in spans if s["name"] == name and s["kind"] == kind and s["service"] == service]
    check(len(found) == 1, f"one {kind} span {name!r} in {service}")
    return found[0] if found else {"attributes": {}, "parent": "", "id": ""}


def plugin(path, card_path):
    spans = load(path)
    card = json.load(open(card_path))
    trace = conversation(spans)
    ids = by_id(trace)
    print("Trace")
    check({s["service"] for s in trace} == {"trip-planner", "fx-agent"}, "one trace holds both agents' spans")
    check(not [s for s in spans if s["name"].startswith("a2a.")], "no a2a-sdk legacy spans")

    client = one(trace, "SendStreamingMessage", "CLIENT", "trip-planner")
    server = one(trace, "SendStreamingMessage", "SERVER", "fx-agent")
    check(client["scope"] == "a2a-python-sdk.otel", "the client span comes from a2a-sdk's plugin")
    check(server["scope"] == "opentelemetry.instrumentation.asgi", "the server span is the ASGI HTTP server span")
    check(ids.get(client["parent"], {}).get("name") == "invoke_agent fx_agent", "the client span is a child of ADK's invoke_agent fx_agent")
    # The conventions define a CLIENT invoke_agent span for remote agents,
    # naming A2A endpoints as an example. ADK records the call as INTERNAL.
    check(ids.get(client["parent"], {}).get("kind") == "INTERNAL", "ADK's invoke_agent fx_agent on the planner is INTERNAL, not CLIENT")
    post = ids.get(server["parent"], {})
    check(post.get("name") == "POST" and post.get("parent") == client["id"], "client span -> httpx POST -> server span")
    check(any(s["name"] == "invoke_workflow fx_agent" and s["parent"] == server["id"] for s in trace),
          "fx_agent's invoke_workflow is a child of the server span")
    check("http.request.method" in server["attributes"], "the server span keeps its HTTP attributes")

    print("A2A attributes on both spans")
    interface = card["supportedInterfaces"][0]
    expected = {
        "a2a.method.name": "SendStreamingMessage",
        "a2a.protocol.version": interface["protocolVersion"],
        "gen_ai.agent.name": card["name"],
        "gen_ai.agent.description": card["description"],
        "gen_ai.agent.version": card["version"],
    }
    for key, want in expected.items():
        check(client["attributes"].get(key) == want and server["attributes"].get(key) == want, f"{key} = {want!r}")
    for key in ("a2a.task.id", "a2a.message.id", "gen_ai.conversation.id"):
        c, s = client["attributes"].get(key), server["attributes"].get(key)
        check(bool(c) and c == s, f"{key} is set and the same on both")
    url = urlparse(interface["url"])
    check(client["attributes"].get("server.address") == url.hostname, f"client server.address = {url.hostname!r}")
    check(int(client["attributes"].get("server.port", 0)) == url.port, f"client server.port = {url.port}")
    check(not any(k.startswith("a2a.") for s in trace if s not in (client, server) for k in s["attributes"]),
          "no other span carries a2a.* attributes")
    check(len(trace) == 18, f"the conversation trace has 18 spans ({len(trace)})")

    print("Conversation IDs")
    context_id = client["attributes"].get("gen_ai.conversation.id")
    fx_invoke = next((s for s in trace if s["name"] == "invoke_agent fx_agent" and s["service"] == "fx-agent"), {"attributes": {}})
    planner = next((s for s in trace if s["name"] == "invoke_agent trip_planner"), {"attributes": {}})
    check(fx_invoke["attributes"].get("gen_ai.conversation.id") == context_id, "fx_agent's spans use the A2A context ID")
    check(planner["attributes"].get("gen_ai.conversation.id") not in (None, context_id), "the planner's spans use a different ID")

    print("Agent Card")
    planner_side = next((s for s in trace if s["name"] == "invoke_agent fx_agent" and s["service"] == "trip-planner"), {"attributes": {}})
    check(planner_side["attributes"].get("gen_ai.agent.description") == "", "ADK's invoke_agent fx_agent on the planner has an empty description")
    check({s["id"] for s in card["skills"]} == {"fx_agent", "fx_agent-get_exchange_rate"}, "the card lists two skills")
    check(not any(k.startswith(("a2a.skill", "gen_ai.agent.skill")) for s in trace for k in s["attributes"]),
          "no span records the card's skills")


def no_plugin(path):
    spans = load(path)
    trace = conversation(spans)
    print("Trace without the plugin")
    check({s["service"] for s in trace} == {"trip-planner", "fx-agent"}, "one trace still holds both agents' spans")
    legacy = [s for s in trace if s["name"].startswith("a2a.")]
    check(len(legacy) == 82, f"a2a-sdk's legacy tracing adds 82 spans named after Python methods ({len(legacy)})")
    fx_legacy = [s for s in legacy if s["service"] == "fx-agent"]
    fx_server = [s for s in fx_legacy if s["kind"] == "SERVER"]
    check((len(fx_server), len(fx_legacy)) == (71, 72), f"71 of the 72 legacy spans in fx-agent are SERVER ({len(fx_server)} of {len(fx_legacy)})")
    check(len(trace) == 99, f"the conversation trace has 99 spans ({len(trace)})")
    check(not any(s["name"] == "SendStreamingMessage" for s in trace), "no span is named after the A2A method")
    check(any(s["name"] == "POST /" and s["kind"] == "SERVER" for s in trace), "the server span is named 'POST /'")
    check(not any(k.startswith("a2a.") for s in trace for k in s["attributes"]), "no span carries a2a.* attributes")


def live_check(path):
    found = collect(json.load(open(path)))
    print("Live-check against the GenAI conventions v0.1.0")
    for span in ("SendStreamingMessage (client)", "SendStreamingMessage (server)"):
        check(span in found and not found[span], f"{span}: no findings")
    for span in ("invoke_workflow trip_planner (internal)", "invoke_workflow fx_agent (internal)"):
        check("violation: missing_attribute gen_ai.workflow.name" in found.get(span, ()),
              f"{span}: gen_ai.workflow.name is not in the conventions")
    inference = "generate_content claude-haiku-5-5 (internal)"
    check("violation: kind_mismatch" in found.get(inference, ()), f"{inference}: INTERNAL where the conventions say CLIENT")
    check("violation: missing_attribute gen_ai.usage.cache_creation.input_tokens" in found.get(inference, ()),
          f"{inference}: gen_ai.usage.cache_creation.input_tokens is the old name")
    check(not found.get("anthropic.messages.create (client)"), "anthropic.messages.create (client): no findings")


if __name__ == "__main__":
    {"plugin": lambda: plugin(sys.argv[2], sys.argv[3]),
     "no-plugin": lambda: no_plugin(sys.argv[2]),
     "live-check": lambda: live_check(sys.argv[2])}[sys.argv[1]]()
    sys.exit(1 if failures else 0)
