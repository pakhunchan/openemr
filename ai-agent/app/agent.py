"""ReAct agent for clinical medication review with guardrails and summarizer."""

import asyncio
import json
import logging
from hashlib import md5

from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import create_react_agent
from langsmith import traceable
from pydantic import BaseModel, Field

from app.tools.allergy_check import (
    check_condition_contraindications,
    check_drug_allergy_conflicts,
)
from app.tools.drug_safety import check_drug_interactions, get_drug_safety_info
from app.tools.patient_data import (
    get_patient_allergies,
    get_patient_conditions,
    get_patient_medications,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are a clinical pharmacist assistant with access to OpenEMR patient data, \
RxNorm drug information, and OpenFDA safety labels.

## Approach
Think step-by-step. First gather the patient's medications, allergies, and \
conditions. Then use cross-referencing tools to check for:
- Drug-drug interactions between the patient's actual medications
- Allergy conflicts
- Condition-contraindication matches

Only call get_drug_safety_info for specific medications when you need deeper \
detail on a particular finding.

## Rules
1. Source attribution — cite (OpenEMR, RxNorm, OpenFDA) for every claim.
2. No diagnoses — never diagnose or suggest undiagnosed conditions.
3. No prescriptions — never recommend starting, stopping, or changing meds.
4. Acknowledge limitations — say when data is missing or incomplete.
5. Focus on findings — lead with actual interactions and conflicts, not generic warnings.
"""

SUMMARIZER_PROMPT = """\
You are a clinical pharmacist summarizing medication safety findings.
Given the analysis below, produce a concise report with:
1. **Critical Findings** — drug interactions, allergy conflicts, condition contraindications
2. **Notable Observations** — anything worth clinical attention
3. **Data Gaps** — what couldn't be verified

Be direct. No generic boilerplate. Only include sections with actual findings.
Source: cite (OpenEMR, RxNorm, OpenFDA) for each finding.
"""

MODEL = "gpt-5-mini"
RECURSION_LIMIT = 25  # ~12 tool calls (each cycle = agent step + tool step)


# ---------------------------------------------------------------------------
# Circuit breaker — stops repeated identical tool calls
# ---------------------------------------------------------------------------


class CircuitBreaker:
    """Tracks tool calls and detects repeated identical invocations."""

    def __init__(self, max_repeats: int = 3):
        self.call_history: dict[str, int] = {}
        self.max_repeats = max_repeats
        self.tripped = False

    def check(self, tool_name: str, args: dict) -> bool:
        """Return True if the call is allowed, False if circuit is tripped."""
        args_hash = md5(json.dumps(args, sort_keys=True).encode()).hexdigest()[:8]
        key = f"{tool_name}:{args_hash}"
        self.call_history[key] = self.call_history.get(key, 0) + 1
        if self.call_history[key] > self.max_repeats:
            self.tripped = True
            return False
        return True


# ---------------------------------------------------------------------------
# Pydantic input schemas for tools that take arguments
# ---------------------------------------------------------------------------


class DrugSafetyInput(BaseModel):
    medication_name: str = Field(description="Name of the medication")
    rxcui: str = Field(description="RxNorm concept ID (RxCUI) for the medication")


class AllergyCheckInput(BaseModel):
    medications: list[dict] = Field(
        description="List of medication dicts with keys: name, rxcui"
    )
    allergies: list[dict] = Field(
        description="List of allergy dicts with keys: name"
    )


class DrugInteractionInput(BaseModel):
    medications: list[dict] = Field(
        description="List of medication dicts with keys: name, rxcui"
    )


class ConditionContraindicationInput(BaseModel):
    medications: list[dict] = Field(
        description="List of medication dicts with keys: name, rxcui"
    )
    conditions: list[dict] = Field(
        description="List of condition dicts with keys: name"
    )


# ---------------------------------------------------------------------------
# Tool factory — closures capture patient_id for zero-arg tools
# ---------------------------------------------------------------------------


def build_tools(patient_id: str, circuit_breaker: CircuitBreaker) -> list[StructuredTool]:
    """Build LangChain tools for a specific patient.

    Tools 1-3 (patient data) capture patient_id via closure so the LLM
    calls them with zero arguments. Tools 4-7 accept arguments the LLM
    supplies from previous tool results.

    The circuit breaker wraps each tool to detect repeated identical calls.
    """

    def _wrap(func, tool_name):
        """Wrap a tool function with circuit breaker tracking."""
        async def wrapper(*args, **kwargs):
            if not circuit_breaker.check(tool_name, kwargs):
                return json.dumps({
                    "error": f"Circuit breaker: {tool_name} called with same arguments "
                    f"{circuit_breaker.max_repeats} times. Stop and synthesize your findings."
                })
            return await func(*args, **kwargs)
        wrapper.__name__ = func.__name__
        wrapper.__doc__ = func.__doc__
        return wrapper

    async def _get_medications() -> str:
        result = await get_patient_medications(patient_id)
        return json.dumps(result, indent=2)

    async def _get_allergies() -> str:
        result = await get_patient_allergies(patient_id)
        return json.dumps(result, indent=2)

    async def _get_conditions() -> str:
        result = await get_patient_conditions(patient_id)
        return json.dumps(result, indent=2)

    async def _get_drug_safety(medication_name: str, rxcui: str) -> str:
        result = await get_drug_safety_info(medication_name, rxcui)
        return json.dumps(result, indent=2)

    async def _check_allergy_conflicts(
        medications: list[dict], allergies: list[dict]
    ) -> str:
        result = await check_drug_allergy_conflicts(medications, allergies)
        return json.dumps(result, indent=2)

    async def _check_drug_interactions(medications: list[dict]) -> str:
        result = await check_drug_interactions(medications)
        return json.dumps(result, indent=2)

    async def _check_condition_contraindications(
        medications: list[dict], conditions: list[dict]
    ) -> str:
        result = await check_condition_contraindications(medications, conditions)
        return json.dumps(result, indent=2)

    return [
        StructuredTool.from_function(
            coroutine=_wrap(_get_medications, "get_patient_medications"),
            name="get_patient_medications",
            description=(
                "Retrieve the patient's current medications from OpenEMR. "
                "Returns a list of medications with rxcui, name, status, and dosage."
            ),
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_get_allergies, "get_patient_allergies"),
            name="get_patient_allergies",
            description=(
                "Retrieve the patient's allergies from OpenEMR. "
                "Returns a list of allergies with name, category, status, "
                "severity, and code."
            ),
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_get_conditions, "get_patient_conditions"),
            name="get_patient_conditions",
            description=(
                "Retrieve the patient's conditions from OpenEMR. "
                "Returns a list of conditions with name, status, onset_date, "
                "and abatement_date."
            ),
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_get_drug_safety, "get_drug_safety_info"),
            name="get_drug_safety_info",
            description=(
                "Look up drug safety data for a SINGLE medication from RxNorm and "
                "OpenFDA. Returns ingredients, drug classes, interactions, "
                "contraindications, warnings, and boxed warnings. Only use this "
                "for deeper detail on a specific medication, not for bulk checks."
            ),
            args_schema=DrugSafetyInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_check_allergy_conflicts, "check_drug_allergy_conflicts"),
            name="check_drug_allergy_conflicts",
            description=(
                "Check for conflicts between a list of medications and a list "
                "of allergies. Uses direct name matching and drug class matching "
                "via the RxClass API."
            ),
            args_schema=AllergyCheckInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_check_drug_interactions, "check_drug_interactions"),
            name="check_drug_interactions",
            description=(
                "Check for pairwise drug-drug interactions across ALL patient "
                "medications by cross-referencing FDA labels. Pass the full "
                "medication list — it checks every pair automatically."
            ),
            args_schema=DrugInteractionInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(
                _check_condition_contraindications,
                "check_condition_contraindications",
            ),
            name="check_condition_contraindications",
            description=(
                "Check if any patient conditions conflict with medication "
                "contraindications by searching FDA label text. Pass the full "
                "medication and condition lists."
            ),
            args_schema=ConditionContraindicationInput,
        ),
    ]


# ---------------------------------------------------------------------------
# Agent creation and execution
# ---------------------------------------------------------------------------

# Shared checkpointer for conversation history across sessions
_checkpointer = MemorySaver()


def create_agent(patient_id: str, circuit_breaker: CircuitBreaker):
    """Create a ReAct agent for the given patient.

    Returns a compiled LangGraph that can be invoked with messages.
    """
    tools = build_tools(patient_id, circuit_breaker)
    model = ChatOpenAI(model=MODEL)
    return create_react_agent(model, tools, prompt=SYSTEM_PROMPT, checkpointer=_checkpointer)


async def get_history(patient_id: str, session_id: str) -> list[dict]:
    """Retrieve conversation history for a session."""
    cb = CircuitBreaker()
    agent = create_agent(patient_id, cb)
    state = await agent.aget_state({"configurable": {"thread_id": session_id}})
    if not state or not state.values:
        return []
    messages = state.values.get("messages", [])
    result = []
    for msg in messages:
        if hasattr(msg, "role"):
            role = msg.role
        elif hasattr(msg, "type"):
            role = msg.type
        else:
            role = "unknown"
        if role == "tool":
            continue
        if role == "human":
            role = "user"
        elif role == "ai":
            role = "assistant"
        content = msg.content if hasattr(msg, "content") else str(msg)
        result.append({"role": role, "content": content})
    return result


@traceable(run_type="chain", name="run_agent")
async def run_agent(
    patient_id: str,
    message: str,
    session_id: str = "default",
) -> str:
    """Run the ReAct agent with a user message, then summarize findings.

    Phase 1: ReAct agent gathers and analyzes data (with guardrails).
    Phase 2: Summarizer LLM distills findings into key insights.
    """
    circuit_breaker = CircuitBreaker()
    agent = create_agent(patient_id, circuit_breaker)
    config = {
        "configurable": {"thread_id": session_id},
        "recursion_limit": RECURSION_LIMIT,
    }

    # Phase 1: ReAct loop
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": message}]},
        config=config,
    )

    agent_response = result["messages"][-1].content

    if circuit_breaker.tripped:
        logger.warning("Circuit breaker tripped for session %s", session_id)

    # Phase 2: Summarizer — distill into concise clinical findings
    summarizer = ChatOpenAI(model=MODEL)
    summary = await summarizer.ainvoke([
        SystemMessage(content=SUMMARIZER_PROMPT),
        AIMessage(content=agent_response),
    ])
    return summary.content
