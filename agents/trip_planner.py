"""trip_planner: plans trips and hands currency questions to fx_agent over A2A."""

import asyncio
import os
import sys

from google.adk.agents import LlmAgent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.models.anthropic_llm import AnthropicLlm
from google.adk.runners import InMemoryRunner
from google.genai import types

import telemetry

provider = telemetry.setup("trip-planner")

FX_AGENT_URL = os.getenv("FX_AGENT_URL", "http://localhost:8001")

fx_agent = RemoteA2aAgent(
    name="fx_agent",
    agent_card=f"{FX_AGENT_URL}/.well-known/agent-card.json",
)

planner = LlmAgent(
    name="trip_planner",
    model=AnthropicLlm(model="claude-haiku-5-5", max_tokens=1024),
    description="Plans trips.",
    instruction="Help plan trips. Hand currency questions to fx_agent.",
    sub_agents=[fx_agent],
)


async def main(question: str) -> None:
    runner = InMemoryRunner(agent=planner, app_name="trip-planner")
    session = await runner.session_service.create_session(app_name="trip-planner", user_id="demo")
    message = types.Content(role="user", parts=[types.Part(text=question)])
    answers = []
    async for event in runner.run_async(user_id="demo", session_id=session.id, new_message=message):
        if event.is_final_response() and event.content and event.content.parts:
            text = "".join(part.text or "" for part in event.content.parts).strip()
            answer = f"{event.author}: {text}"
            if text and answer not in answers:  # ADK reports the remote agent's answer twice
                answers.append(answer)
                print(answer)
    provider.shutdown()


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "I have 500 EUR for Copenhagen. How many DKK is that?"))
