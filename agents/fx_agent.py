"""fx_agent: converts currencies, served over A2A on port 8001."""

import uvicorn
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent
from google.adk.models.anthropic_llm import AnthropicLlm
from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware

import telemetry

telemetry.setup("fx-agent")

RATES = {("EUR", "DKK"): 7.46, ("USD", "DKK"): 6.38, ("EUR", "USD"): 1.17}


def get_exchange_rate(base: str, quote: str) -> dict:
    """Returns how many units of `quote` one unit of `base` buys."""
    rate = RATES.get((base.upper(), quote.upper()))
    if rate is None:
        return {"error": f"no rate for {base}/{quote}"}
    return {"base": base.upper(), "quote": quote.upper(), "rate": rate}


agent = LlmAgent(
    name="fx_agent",
    model=AnthropicLlm(model="claude-haiku-5-5", max_tokens=1024),
    description="Converts amounts between currencies at today's rate.",
    instruction="Convert amounts with get_exchange_rate. Answer in one sentence.",
    tools=[get_exchange_rate],
)

# to_a2a serves the Agent Card at /.well-known/agent-card.json and A2A
# JSON-RPC at /. The middleware creates the HTTP server span that the plugin
# names and enriches.
app = OpenTelemetryMiddleware(
    to_a2a(agent, host="localhost", port=8001),
    exclude_spans=["receive", "send"],
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
