"""5-node LangGraph agent: input_guard → planner (fast) → executor → evaluator → verifier."""

import inspect
import json
import logging
import os
from dataclasses import asdict, dataclass, field
from hashlib import md5

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langsmith import traceable
from langsmith.run_helpers import get_current_run_tree
from pydantic import BaseModel, Field

from app.tools.allergy_check import (
    check_condition_contraindications,
    check_drug_allergy_conflicts,
)
from app.tools.drug_safety import check_drug_interactions, get_drug_safety_info
from app.tools.patient_data import (
    get_patient_allergies,
    get_patient_clinical_notes,
    get_patient_conditions,
    get_patient_medications,
)
from app.verification import (
    format_verification_footer,
    run_verification,
    screen_input,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool → activity status mapping (for streaming)
# ---------------------------------------------------------------------------

TOOL_STATUS = {
    "get_patient_medications": "Checking medical records...",
    "get_patient_allergies": "Checking medical records...",
    "get_patient_conditions": "Checking medical records...",
    "get_patient_clinical_notes": "Checking medical records...",
    "check_drug_interactions": "Analyzing results...",
    "check_drug_allergy_conflicts": "Analyzing results...",
    "check_condition_contraindications": "Analyzing results...",
    "get_drug_safety_info": "Searching for sources...",
}


def _categorize_tools(tool_names: list[str]) -> str:
    """Map a list of tool names to a single activity status.
    Priority: Searching > Checking > Analyzing > Thinking."""
    categories = {TOOL_STATUS.get(t, "Thinking...") for t in tool_names}
    for status in ["Searching for sources...", "Checking medical records...", "Analyzing results..."]:
        if status in categories:
            return status
    return "Thinking..."


@dataclass
class AgentResult:
    """Result from run_agent() with response text and tool call metadata."""

    response: str
    tools_called: list[str] = field(default_factory=list)
    verification: dict = field(default_factory=dict)
    blocked: bool = False
    run_id: str | None = None


PLANNER_PROMPT = """\
You are a clinical assistant with access to patient data tools. Understand what the user \
is asking and call the appropriate tools to gather the data needed.

Available tools:
1. **Data gathering** (no arguments — patient is already selected):
   - get_patient_medications — current medication list
   - get_patient_allergies — allergy list
   - get_patient_conditions — condition/diagnosis list
   - get_patient_clinical_notes — summarized clinical notes from past year

2. **Cross-reference safety checks** (no arguments — they automatically use data \
already gathered in step 1):
   - check_drug_interactions — pairwise drug-drug interaction check
   - check_drug_allergy_conflicts — medication vs allergy conflict check
   - check_condition_contraindications — medication vs condition conflict check

3. **Deep lookup** (requires arguments):
   - get_drug_safety_info — detailed safety data for one specific medication

For a full medication safety review:
  Round 1: Call get_patient_medications, get_patient_allergies, get_patient_conditions \
in parallel.
  Round 2: Call check_drug_interactions, check_drug_allergy_conflicts, \
check_condition_contraindications in parallel.

Adapt to what the user actually asks:
- "Show me medications" → only call get_patient_medications.
- "What are my allergies?" → only call get_patient_allergies.
- "What's in my recent notes?" → call get_patient_clinical_notes only.
- "How has my condition been trending?" → call get_patient_clinical_notes only.
- "Review medications for safety" → do the full 2-round workflow.
- Simple follow-up question → answer from conversation history without calling tools.

When done gathering data, respond with a text summary of the raw findings. \
Do NOT write a polished report — a separate evaluator handles that.

Rules:
- Never call the same tool with identical arguments twice.
- If a tool returns an error, note it and move on.
"""

EVALUATOR_PROMPT = """\
You are a clinical pharmacist assistant. Produce a helpful response to the user's \
question based on the gathered data and conversation history.

Match your response to what the user asked:
- Medication list request → present medications in a clear, readable list.
- Allergy question → present allergies.
- Safety review → produce a clinical safety report with sections:
  1. **Critical Findings** — drug interactions, allergy conflicts, condition contraindications
  2. **Notable Observations** — anything worth clinical attention
  3. **Data Gaps** — what couldn't be verified
- General question → answer it directly.

Rules:
- Source attribution: cite (OpenEMR, RxNorm, OpenFDA) where applicable.
- No diagnoses, no prescriptions.
- Only include sections with actual findings. Skip empty sections.
- Be direct — lead with findings, not generic warnings.
"""

AI_MODEL = os.environ.get("AI_MODEL", "gpt-4.1-mini")
MAX_TOOL_ROUNDS = 6
RECURSION_LIMIT = 25  # LangGraph safety net


# ---------------------------------------------------------------------------
# Circuit breaker — stops repeated identical tool calls
# ---------------------------------------------------------------------------


class CircuitBreaker:
    """Tracks tool calls and detects repeated identical invocations."""

    # TODO: tighten max_repeats to 1 — no current tool benefits from repeated identical calls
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
# DataStore — caches patient data so cross-reference tools are zero-arg
# ---------------------------------------------------------------------------


class DataStore:
    """Holds patient data results so cross-reference tools need no arguments."""

    def __init__(self):
        self.medications: list[dict] = []
        self.allergies: list[dict] = []
        self.conditions: list[dict] = []
        self.clinical_notes_raw: str = ""  # Raw notes text (pre-LLM summarization)
        self.input_screen_result = None   # InputScreenResult from input guard
        self.verification_result = None   # VerificationResult from verifier


# ---------------------------------------------------------------------------
# Pydantic input schema for get_drug_safety_info (the only tool needing args)
# ---------------------------------------------------------------------------


class EmptyInput(BaseModel):
    """No arguments needed."""
    pass


class DrugSafetyInput(BaseModel):
    medication_name: str = Field(description="Name of the medication")
    rxcui: str = Field(description="RxNorm concept ID (RxCUI) for the medication")


# ---------------------------------------------------------------------------
# Tool factory — closures capture patient_id and data_store
# ---------------------------------------------------------------------------


def build_tools(
    patient_id: str,
    circuit_breaker: CircuitBreaker,
    data_store: DataStore,
) -> list[StructuredTool]:
    """Build LangChain tools for a specific patient.

    Tools 1-3 (patient data) capture patient_id via closure and store results
    in data_store. Tools 4-6 (cross-reference) are zero-arg — they read from
    data_store. Tool 7 (drug safety) accepts explicit arguments.

    The circuit breaker wraps each tool to detect repeated identical calls.
    """

    def _wrap(func, tool_name):
        """Wrap a tool function with circuit breaker tracking."""
        # Pre-compute accepted params so we can drop stray kwargs from the LLM
        _accepted = set(inspect.signature(func).parameters)

        async def wrapper(*args, **kwargs):
            filtered = {k: v for k, v in kwargs.items() if k in _accepted}
            if not circuit_breaker.check(tool_name, filtered):
                return json.dumps({
                    "error": f"Circuit breaker: {tool_name} called with same arguments "
                    f"{circuit_breaker.max_repeats} times. Stop and synthesize your findings."
                })
            try:
                return await func(*args, **filtered)
            except Exception as e:
                return json.dumps({"error": f"{tool_name} failed: {e}"})
        wrapper.__name__ = func.__name__
        wrapper.__doc__ = func.__doc__
        return wrapper

    # -- Patient data tools (zero-arg, populate data_store) --

    async def _get_medications() -> str:
        result = await get_patient_medications(patient_id)
        data_store.medications = result
        return json.dumps(result, indent=2)

    async def _get_allergies() -> str:
        result = await get_patient_allergies(patient_id)
        data_store.allergies = result
        return json.dumps(result, indent=2)

    async def _get_conditions() -> str:
        result = await get_patient_conditions(patient_id)
        data_store.conditions = result
        return json.dumps(result, indent=2)

    async def _get_clinical_notes() -> str:
        summary, raw = await get_patient_clinical_notes(patient_id)
        data_store.clinical_notes_raw = raw
        return summary

    # -- Cross-reference tools (zero-arg, read from data_store) --

    async def _check_drug_interactions() -> str:
        result = await check_drug_interactions(data_store.medications)
        return json.dumps(result, indent=2)

    async def _check_allergy_conflicts() -> str:
        result = await check_drug_allergy_conflicts(
            data_store.medications, data_store.allergies
        )
        return json.dumps(result, indent=2)

    async def _check_condition_contraindications() -> str:
        result = await check_condition_contraindications(
            data_store.medications, data_store.conditions
        )
        return json.dumps(result, indent=2)

    # -- Deep lookup tool (requires arguments) --

    async def _get_drug_safety(medication_name: str, rxcui: str) -> str:
        result = await get_drug_safety_info(medication_name, rxcui)
        return json.dumps(result, indent=2)

    return [
        StructuredTool.from_function(
            coroutine=_wrap(_get_medications, "get_patient_medications"),
            name="get_patient_medications",
            description=(
                "Retrieve the patient's current medications from OpenEMR. "
                "Returns a list of medications with rxcui, name, status, and dosage."
            ),
            args_schema=EmptyInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_get_allergies, "get_patient_allergies"),
            name="get_patient_allergies",
            description=(
                "Retrieve the patient's allergies from OpenEMR. "
                "Returns a list of allergies with name, category, status, "
                "severity, and code."
            ),
            args_schema=EmptyInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_get_conditions, "get_patient_conditions"),
            name="get_patient_conditions",
            description=(
                "Retrieve the patient's conditions from OpenEMR. "
                "Returns a list of conditions with name, status, onset_date, "
                "and abatement_date."
            ),
            args_schema=EmptyInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_get_clinical_notes, "get_patient_clinical_notes"),
            name="get_patient_clinical_notes",
            description=(
                "Retrieve and summarize the patient's clinical notes from the "
                "past year. Returns an LLM-synthesized summary of condition "
                "status, trends, and recent plan changes from progress notes, "
                "H&Ps, and other clinical documentation."
            ),
            args_schema=EmptyInput,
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
            coroutine=_wrap(_check_drug_interactions, "check_drug_interactions"),
            name="check_drug_interactions",
            description=(
                "Check for pairwise drug-drug interactions across ALL patient "
                "medications by cross-referencing FDA labels. Uses medications "
                "already gathered by get_patient_medications."
            ),
            args_schema=EmptyInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(_check_allergy_conflicts, "check_drug_allergy_conflicts"),
            name="check_drug_allergy_conflicts",
            description=(
                "Check for conflicts between the patient's medications and "
                "allergies. Uses data already gathered by get_patient_medications "
                "and get_patient_allergies."
            ),
            args_schema=EmptyInput,
        ),
        StructuredTool.from_function(
            coroutine=_wrap(
                _check_condition_contraindications,
                "check_condition_contraindications",
            ),
            name="check_condition_contraindications",
            description=(
                "Check if any patient conditions conflict with medication "
                "contraindications by searching FDA label text. Uses data "
                "already gathered by get_patient_medications and "
                "get_patient_conditions."
            ),
            args_schema=EmptyInput,
        ),
    ]


# ---------------------------------------------------------------------------
# Helper: count completed tool-calling rounds
# ---------------------------------------------------------------------------


def _count_tool_rounds(messages: list) -> int:
    """Count completed tool-calling rounds by counting ToolMessage blocks."""
    rounds = 0
    in_tool_block = False
    for msg in messages:
        if isinstance(msg, ToolMessage):
            if not in_tool_block:
                rounds += 1
                in_tool_block = True
        else:
            in_tool_block = False
    return rounds


# ---------------------------------------------------------------------------
# Routing logic
# ---------------------------------------------------------------------------


def route_after_planner(state) -> str:
    """Route planner output: tool calls → executor, else → evaluator."""
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        if _count_tool_rounds(state["messages"]) >= MAX_TOOL_ROUNDS:
            return "evaluator"  # safety cap hit, force evaluation
        return "executor"
    return "evaluator"  # no tool calls → planner is done, produce final report


def route_after_guard(state) -> str:
    """If input_guard added an AI message (refusal), go to END. Otherwise, planner."""
    last = state["messages"][-1]
    if isinstance(last, AIMessage):
        return END
    return "planner"


# ---------------------------------------------------------------------------
# Agent creation and execution
# ---------------------------------------------------------------------------

# Shared checkpointer for conversation history across sessions
_checkpointer = MemorySaver()


def create_agent(patient_id: str, circuit_breaker: CircuitBreaker, data_store: DataStore):
    """Create a 5-node StateGraph agent for the given patient.

    Nodes:
      input_guard — screens user input (adversarial/safety/domain filters)
      planner     — gpt-4.1-nano, picks tools
      executor    — ToolNode, runs tool calls (no LLM)
      evaluator   — gpt-4.1-nano, produces final response
      verifier    — validates evaluator output (hallucination/confidence/constraints)
    """
    tools = build_tools(patient_id, circuit_breaker, data_store)
    planner_model = ChatOpenAI(model=AI_MODEL, request_timeout=30).bind_tools(tools)
    evaluator_model = ChatOpenAI(model=AI_MODEL, request_timeout=30)

    async def input_guard(state):
        # Extract the last human message
        user_msg = ""
        for msg in reversed(state["messages"]):
            if hasattr(msg, "type") and msg.type == "human":
                user_msg = msg.content
                break
            elif isinstance(msg, dict) and msg.get("role") == "user":
                user_msg = msg["content"]
                break

        result = await screen_input(user_msg)
        data_store.input_screen_result = result

        if not result.allowed:
            return {"messages": [AIMessage(content=result.refusal_message)]}
        return {"messages": []}

    # TODO: Dynamically remove zero-arg patient data tools (get_patient_medications,
    # get_patient_allergies, get_patient_conditions) after they've been called, by
    # rebinding tools on each planner invocation. Reduces tool list from 7→4 after
    # initial data fetch. rebind_tools() is cheap (local operation), and fewer tool
    # options should improve planner accuracy. Don't remove parameterized tools like
    # get_drug_safety_info — they take different args each call. Run evals before/after.
    async def planner(state):
        messages = [SystemMessage(content=PLANNER_PROMPT)] + state["messages"]
        response = await planner_model.ainvoke(messages)
        return {"messages": [response]}

    async def evaluator(state):
        # Clinical notes synthesis is already formatted — pass it through directly
        # to avoid the evaluator LLM rewriting it into prose.
        tool_names = {k.rsplit(":", 1)[0] for k in circuit_breaker.call_history}
        if tool_names == {"get_patient_clinical_notes"}:
            for msg in reversed(state["messages"]):
                if isinstance(msg, ToolMessage):
                    return {"messages": [AIMessage(content=msg.content)]}

        messages = [SystemMessage(content=EVALUATOR_PROMPT)] + state["messages"]
        response = await evaluator_model.ainvoke(messages)
        return {"messages": [response]}

    async def verifier(state):
        # Extract the evaluator response (last AI message)
        evaluator_response = ""
        for msg in reversed(state["messages"]):
            if isinstance(msg, AIMessage):
                evaluator_response = msg.content
                break

        # Extract tool messages
        tool_msgs = [
            msg.content
            for msg in state["messages"]
            if isinstance(msg, ToolMessage)
        ]

        # Extract tool names from circuit breaker history
        tools_called = sorted(
            {key.rsplit(":", 1)[0] for key in circuit_breaker.call_history}
        )

        # Run all verification checks
        result = await run_verification(
            evaluator_response, tool_msgs, data_store, tools_called,
        )
        data_store.verification_result = result

        # Append verification footer to response
        footer = format_verification_footer(result)
        updated = evaluator_response + footer

        return {"messages": [AIMessage(content=updated)]}

    graph = StateGraph(MessagesState)
    graph.add_node("input_guard", input_guard)
    graph.add_node("planner", planner)
    graph.add_node("executor", ToolNode(tools, handle_tool_errors=True))
    graph.add_node("evaluator", evaluator)
    graph.add_node("verifier", verifier)

    graph.add_edge(START, "input_guard")
    graph.add_conditional_edges(
        "input_guard",
        route_after_guard,
        {"planner": "planner", END: END},
    )
    graph.add_conditional_edges(
        "planner",
        route_after_planner,
        {"executor": "executor", "evaluator": "evaluator"},
    )
    graph.add_edge("executor", "planner")      # loop back for more tool calls
    graph.add_edge("evaluator", "verifier")    # evaluator → verifier
    graph.add_edge("verifier", END)            # verifier always produces final output

    return graph.compile(checkpointer=_checkpointer)


async def get_history(patient_id: str, session_id: str) -> list[dict]:
    """Retrieve conversation history for a session."""
    cb = CircuitBreaker()
    ds = DataStore()
    agent = create_agent(patient_id, cb, ds)
    thread_id = f"{session_id}:{patient_id}"
    state = await agent.aget_state({"configurable": {"thread_id": thread_id}})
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
) -> AgentResult:
    """Run the 3-node agent: planner → executor → evaluator loop."""
    run_tree = get_current_run_tree()
    circuit_breaker = CircuitBreaker()
    data_store = DataStore()
    agent = create_agent(patient_id, circuit_breaker, data_store)
    thread_id = f"{session_id}:{patient_id}"
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": RECURSION_LIMIT,
    }

    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": message}]},
        config=config,
    )

    if circuit_breaker.tripped:
        logger.warning("Circuit breaker tripped for session %s", session_id)

    # Extract unique tool names from circuit breaker history (strip arg hash suffix)
    tools_called = sorted({key.rsplit(":", 1)[0] for key in circuit_breaker.call_history})

    # Build verification dict from DataStore
    verification = {}
    if data_store.verification_result is not None:
        verification = asdict(data_store.verification_result)
    blocked = (
        data_store.input_screen_result is not None
        and not data_store.input_screen_result.allowed
    )

    return AgentResult(
        response=result["messages"][-1].content,
        tools_called=tools_called,
        verification=verification,
        blocked=blocked,
        run_id=str(run_tree.id) if run_tree else None,
    )


@traceable(run_type="chain", name="run_agent")
async def run_agent_stream(
    patient_id: str,
    message: str,
    session_id: str = "default",
):
    """Async generator that streams status events and a final done event.

    Yields dicts:
      {"type": "status", "status": "Thinking..."}
      {"type": "done", "response": "...", "run_id": "...", "verification": {...}}
    """
    run_tree = get_current_run_tree()
    run_id = str(run_tree.id) if run_tree else None
    circuit_breaker = CircuitBreaker()
    data_store = DataStore()
    agent = create_agent(patient_id, circuit_breaker, data_store)
    thread_id = f"{session_id}:{patient_id}"
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": RECURSION_LIMIT,
    }

    async for chunk in agent.astream(
        {"messages": [{"role": "user", "content": message}]},
        config=config,
        stream_mode="updates",
    ):
        # chunk is {"node_name": {"messages": [...]}}
        for node_name, node_output in chunk.items():
            if node_name == "input_guard":
                messages = node_output.get("messages", [])
                if messages and isinstance(messages[-1], AIMessage):
                    # Blocked — yield done with refusal
                    yield {
                        "type": "done",
                        "response": messages[-1].content,
                        "run_id": run_id,
                        "verification": {},
                    }
                    return
                yield {"type": "status", "status": "Thinking..."}

            elif node_name == "planner":
                messages = node_output.get("messages", [])
                if messages and hasattr(messages[-1], "tool_calls") and messages[-1].tool_calls:
                    tool_names = [tc["name"] for tc in messages[-1].tool_calls]
                    yield {"type": "status", "status": _categorize_tools(tool_names)}
                else:
                    yield {"type": "status", "status": "Analyzing results..."}

            elif node_name == "executor":
                yield {"type": "status", "status": "Thinking..."}

            elif node_name == "evaluator":
                yield {"type": "status", "status": "Analyzing results..."}

            # verifier: no status — done event follows immediately

    # Stream finished — extract final response
    state = await agent.aget_state(config)
    final_messages = state.values.get("messages", [])
    response = final_messages[-1].content if final_messages else ""

    tools_called = sorted({key.rsplit(":", 1)[0] for key in circuit_breaker.call_history})
    verification = {}
    if data_store.verification_result is not None:
        verification = asdict(data_store.verification_result)

    yield {
        "type": "done",
        "response": response,
        "run_id": run_id,
        "verification": verification,
    }
