"""Unit tests for app.agent — 3-node LangGraph agent."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from app.agent import (
    EVALUATOR_PROMPT,
    MAX_TOOL_ROUNDS,
    PLANNER_PROMPT,
    AgentResult,
    DataStore,
    CircuitBreaker,
    DrugSafetyInput,
    _count_tool_rounds,
    build_tools,
    create_agent,
    route_after_planner,
    run_agent,
)


# ---------------------------------------------------------------------------
# Tests — build_tools
# ---------------------------------------------------------------------------


class TestBuildTools:
    def test_returns_eight_tools(self):
        cb = CircuitBreaker()
        tools = build_tools("test-patient-uuid", cb, DataStore())
        assert len(tools) == 8

    def test_tool_names(self):
        cb = CircuitBreaker()
        tools = build_tools("test-patient-uuid", cb, DataStore())
        names = {t.name for t in tools}
        assert names == {
            "get_patient_medications",
            "get_patient_allergies",
            "get_patient_conditions",
            "get_patient_clinical_notes",
            "get_drug_safety_info",
            "check_drug_allergy_conflicts",
            "check_drug_interactions",
            "check_condition_contraindications",
        }

    def test_all_tools_have_descriptions(self):
        cb = CircuitBreaker()
        tools = build_tools("test-patient-uuid", cb, DataStore())
        for tool in tools:
            assert tool.description, f"Tool {tool.name} has no description"

    @pytest.mark.asyncio
    async def test_medication_tool_calls_underlying_function(self):
        mock_result = [{"rxcui": "314076", "name": "lisinopril", "status": "active", "dosage": ""}]
        cb = CircuitBreaker()
        tools = build_tools("patient-123", cb, DataStore())
        med_tool = next(t for t in tools if t.name == "get_patient_medications")

        with patch("app.agent.get_patient_medications", new_callable=AsyncMock, return_value=mock_result):
            result = await med_tool.ainvoke({})

        assert "lisinopril" in result

    @pytest.mark.asyncio
    async def test_closure_captures_patient_id(self):
        cb = CircuitBreaker()
        tools = build_tools("patient-abc", cb, DataStore())
        med_tool = next(t for t in tools if t.name == "get_patient_medications")

        with patch("app.agent.get_patient_medications", new_callable=AsyncMock, return_value=[]) as mock_fn:
            await med_tool.ainvoke({})
            mock_fn.assert_called_once_with("patient-abc")

    @pytest.mark.asyncio
    async def test_drug_safety_tool_forwards_arguments(self):
        cb = CircuitBreaker()
        tools = build_tools("patient-xyz", cb, DataStore())
        safety_tool = next(t for t in tools if t.name == "get_drug_safety_info")

        with patch("app.agent.get_drug_safety_info", new_callable=AsyncMock, return_value={}) as mock_fn:
            await safety_tool.ainvoke({"medication_name": "lisinopril", "rxcui": "314076"})
            mock_fn.assert_called_once_with("lisinopril", "314076")


# ---------------------------------------------------------------------------
# Tests — Pydantic input schemas
# ---------------------------------------------------------------------------


class TestInputSchemas:
    def test_drug_safety_input_schema(self):
        schema = DrugSafetyInput(medication_name="aspirin", rxcui="1191")
        assert schema.medication_name == "aspirin"
        assert schema.rxcui == "1191"

    def test_data_store_initial_state(self):
        ds = DataStore()
        assert ds.medications == []
        assert ds.allergies == []
        assert ds.conditions == []


# ---------------------------------------------------------------------------
# Tests — Prompts
# ---------------------------------------------------------------------------


class TestPrompts:
    def test_planner_prompt_mentions_tools(self):
        assert "get_patient_medications" in PLANNER_PROMPT
        assert "check_drug_interactions" in PLANNER_PROMPT

    def test_planner_prompt_mentions_parallel(self):
        assert "parallel" in PLANNER_PROMPT.lower()

    def test_evaluator_prompt_contains_clinical_pharmacist_role(self):
        assert "clinical pharmacist" in EVALUATOR_PROMPT.lower()

    def test_evaluator_prompt_contains_source_attribution(self):
        assert "source attribution" in EVALUATOR_PROMPT.lower() or "cite" in EVALUATOR_PROMPT.lower()

    def test_evaluator_prompt_contains_no_diagnoses_rule(self):
        assert "no diagnoses" in EVALUATOR_PROMPT.lower()

    def test_evaluator_prompt_contains_no_prescriptions_rule(self):
        assert "no prescriptions" in EVALUATOR_PROMPT.lower()

    def test_evaluator_prompt_contains_data_gaps(self):
        assert "data gaps" in EVALUATOR_PROMPT.lower()


# ---------------------------------------------------------------------------
# Tests — _count_tool_rounds
# ---------------------------------------------------------------------------


class TestCountToolRounds:
    def test_no_tool_messages(self):
        messages = [AIMessage(content="hello")]
        assert _count_tool_rounds(messages) == 0

    def test_single_tool_block(self):
        messages = [
            AIMessage(content="", tool_calls=[{"id": "1", "name": "t", "args": {}}]),
            ToolMessage(content="result", tool_call_id="1"),
            ToolMessage(content="result2", tool_call_id="2"),
        ]
        assert _count_tool_rounds(messages) == 1

    def test_two_tool_blocks(self):
        messages = [
            AIMessage(content="", tool_calls=[{"id": "1", "name": "t", "args": {}}]),
            ToolMessage(content="r1", tool_call_id="1"),
            AIMessage(content="thinking"),
            AIMessage(content="", tool_calls=[{"id": "2", "name": "t", "args": {}}]),
            ToolMessage(content="r2", tool_call_id="2"),
        ]
        assert _count_tool_rounds(messages) == 2


# ---------------------------------------------------------------------------
# Tests — Routing logic
# ---------------------------------------------------------------------------


class TestRouting:
    def test_route_after_planner_with_tool_calls(self):
        msg = AIMessage(content="", tool_calls=[{"id": "1", "name": "t", "args": {}}])
        state = {"messages": [msg]}
        assert route_after_planner(state) == "executor"

    def test_route_after_planner_no_tool_calls(self):
        msg = AIMessage(content="I'm done gathering data.")
        state = {"messages": [msg]}
        assert route_after_planner(state) == "evaluator"

    def test_route_after_planner_max_rounds_hit(self):
        messages = []
        for i in range(MAX_TOOL_ROUNDS):
            messages.append(AIMessage(content="", tool_calls=[{"id": str(i), "name": "t", "args": {}}]))
            messages.append(ToolMessage(content="result", tool_call_id=str(i)))
            messages.append(AIMessage(content="evaluating"))
        # Final planner call with tool_calls
        final = AIMessage(content="", tool_calls=[{"id": "99", "name": "t", "args": {}}])
        messages.append(final)
        state = {"messages": messages}
        assert route_after_planner(state) == "evaluator"

    def test_route_after_planner_empty_tool_calls(self):
        msg = AIMessage(content="Done gathering.", tool_calls=[])
        state = {"messages": [msg]}
        assert route_after_planner(state) == "evaluator"


# ---------------------------------------------------------------------------
# Tests — Circuit breaker
# ---------------------------------------------------------------------------


class TestCircuitBreaker:
    def test_allows_initial_calls(self):
        cb = CircuitBreaker(max_repeats=2)
        assert cb.check("tool_a", {"x": 1}) is True
        assert cb.check("tool_a", {"x": 1}) is True

    def test_trips_after_max_repeats(self):
        cb = CircuitBreaker(max_repeats=2)
        cb.check("tool_a", {"x": 1})
        cb.check("tool_a", {"x": 1})
        assert cb.check("tool_a", {"x": 1}) is False
        assert cb.tripped is True

    def test_different_args_dont_trip(self):
        cb = CircuitBreaker(max_repeats=1)
        assert cb.check("tool_a", {"x": 1}) is True
        assert cb.check("tool_a", {"x": 2}) is True

    def test_different_tools_dont_trip(self):
        cb = CircuitBreaker(max_repeats=1)
        assert cb.check("tool_a", {"x": 1}) is True
        assert cb.check("tool_b", {"x": 1}) is True


# ---------------------------------------------------------------------------
# Tests — create_agent
# ---------------------------------------------------------------------------


class TestCreateAgent:
    def test_create_agent_returns_compiled_graph(self):
        cb = CircuitBreaker()
        agent = create_agent("patient-123", cb, DataStore())
        assert agent is not None
        # Should have the standard graph interface
        assert hasattr(agent, "ainvoke")
        assert hasattr(agent, "aget_state")


# ---------------------------------------------------------------------------
# Tests — run_agent
# ---------------------------------------------------------------------------


class TestRunAgent:
    @pytest.mark.asyncio
    async def test_returns_agent_result(self):
        mock_message = MagicMock()
        mock_message.content = "Here is the medication review."

        mock_graph = AsyncMock()
        mock_graph.ainvoke.return_value = {"messages": [mock_message]}

        with patch("app.agent.create_agent", return_value=mock_graph):
            result = await run_agent("patient-123", "Review medications")

        assert isinstance(result, AgentResult)
        assert result.response == "Here is the medication review."
        assert isinstance(result.tools_called, list)

    @pytest.mark.asyncio
    async def test_passes_session_id_in_config(self):
        mock_message = MagicMock()
        mock_message.content = "Response"

        mock_graph = AsyncMock()
        mock_graph.ainvoke.return_value = {"messages": [mock_message]}

        with patch("app.agent.create_agent", return_value=mock_graph):
            await run_agent("patient-123", "Hello", session_id="session-42")

        call_kwargs = mock_graph.ainvoke.call_args
        config = call_kwargs.kwargs.get("config") or call_kwargs[1].get("config") or call_kwargs[0][1]
        assert config["configurable"]["thread_id"] == "session-42:patient-123"
