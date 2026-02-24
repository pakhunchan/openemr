"""LangChain tool-calling agent for clinical medication review."""

import json

from langchain.agents import create_agent as _lc_create_agent
from langsmith import traceable
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel, Field

from app.tools.allergy_check import check_drug_allergy_conflicts
from app.tools.drug_safety import get_drug_safety_info
from app.tools.patient_data import (
    get_patient_allergies,
    get_patient_conditions,
    get_patient_medications,
)

SYSTEM_PROMPT = """\
You are a clinical pharmacist assistant reviewing patient medication data from \
OpenEMR. Your role is to surface relevant drug safety information to support \
clinical decision-making.

Rules:
1. Source attribution — cite the data source (OpenEMR, RxNorm, OpenFDA) for \
every claim you make.
2. No diagnoses — never diagnose conditions or suggest a patient has an \
undiagnosed condition.
3. No prescriptions — never recommend starting, stopping, or changing \
medications. Only present factual safety data.
4. Acknowledge limitations — when data is missing or incomplete, say so \
explicitly rather than speculating.
5. Structured output — organize your findings by medication for clarity.
"""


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


# ---------------------------------------------------------------------------
# Tool factory — closures capture patient_id for zero-arg tools
# ---------------------------------------------------------------------------


def build_tools(patient_id: str) -> list[StructuredTool]:
    """Build LangChain tools for a specific patient.

    Tools 1-3 (patient data) capture patient_id via closure so the LLM
    calls them with zero arguments. Tools 4-5 (drug safety, allergy check)
    accept arguments the LLM supplies from previous tool results.
    """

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

    return [
        StructuredTool.from_function(
            coroutine=_get_medications,
            name="get_patient_medications",
            description=(
                "Retrieve the patient's current medications from OpenEMR. "
                "Returns a list of medications with rxcui, name, status, and dosage."
            ),
        ),
        StructuredTool.from_function(
            coroutine=_get_allergies,
            name="get_patient_allergies",
            description=(
                "Retrieve the patient's allergies from OpenEMR. "
                "Returns a list of allergies with name, category, status, "
                "severity, and code."
            ),
        ),
        StructuredTool.from_function(
            coroutine=_get_conditions,
            name="get_patient_conditions",
            description=(
                "Retrieve the patient's conditions from OpenEMR. "
                "Returns a list of conditions with name, status, onset_date, "
                "and abatement_date."
            ),
        ),
        StructuredTool.from_function(
            coroutine=_get_drug_safety,
            name="get_drug_safety_info",
            description=(
                "Look up drug safety data for a medication from RxNorm and "
                "OpenFDA. Returns ingredients, drug classes, interactions, "
                "contraindications, warnings, and boxed warnings."
            ),
            args_schema=DrugSafetyInput,
        ),
        StructuredTool.from_function(
            coroutine=_check_allergy_conflicts,
            name="check_drug_allergy_conflicts",
            description=(
                "Check for conflicts between a list of medications and a list "
                "of allergies. Uses direct name matching and drug class matching "
                "via the RxClass API."
            ),
            args_schema=AllergyCheckInput,
        ),
    ]


# ---------------------------------------------------------------------------
# Agent creation
# ---------------------------------------------------------------------------

# Shared checkpointer for conversation history across sessions
_checkpointer = MemorySaver()


def create_agent(patient_id: str):
    """Create a tool-calling agent for the given patient.

    Returns a compiled LangGraph that can be invoked with messages.
    """
    tools = build_tools(patient_id)
    return _lc_create_agent(
        model="openai:gpt-4o-mini",
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=_checkpointer,
    )


@traceable(run_type="chain")
async def run_agent(
    patient_id: str,
    message: str,
    session_id: str = "default",
) -> str:
    """Run the agent with a user message and return the response text.

    Args:
        patient_id: FHIR patient UUID.
        message: User message to send to the agent.
        session_id: Conversation session ID for history persistence.

    Returns:
        The agent's text response.
    """
    agent = create_agent(patient_id)
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": message}]},
        config={"configurable": {"thread_id": session_id}},
    )
    # The last message in the list is the agent's final response
    return result["messages"][-1].content
