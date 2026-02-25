"""CLI test harness for manual integration testing of the agent.

Usage:
    cd ai-agent
    python -m app.cli <patient_id> [-m "message"] [-s session_id]

Requires OPENAI_API_KEY env var and running OpenEMR Docker instance.
"""

import argparse
import asyncio

from app.agent import run_agent

DEFAULT_MESSAGE = "Review this patient's medications for safety concerns."


async def main() -> None:
    parser = argparse.ArgumentParser(description="OpenEMR Clinical Agent CLI")
    parser.add_argument("patient_id", help="FHIR patient UUID")
    parser.add_argument(
        "-m", "--message", default=DEFAULT_MESSAGE, help="Message to send to the agent"
    )
    parser.add_argument(
        "-s", "--session-id", default="cli-session", help="Session ID for conversation history"
    )
    args = parser.parse_args()

    print(f"Patient: {args.patient_id}")
    print(f"Message: {args.message}")
    print(f"Session: {args.session_id}")
    print("-" * 60)

    result = await run_agent(args.patient_id, args.message, args.session_id)
    print(result.response)


if __name__ == "__main__":
    asyncio.run(main())
