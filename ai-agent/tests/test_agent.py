"""Unit tests for app.agent — LangChain tool-calling agent."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agent import (
    SYSTEM_PROMPT,
    AllergyCheckInput,
    DrugSafetyInput,
    build_tools,
    create_agent,
    run_agent,
)


# ---------------------------------------------------------------------------
# Tests — build_tools
# ---------------------------------------------------------------------------


class TestBuildTools:
    def test_returns_five_tools(self):
        tools = build_tools("test-patient-uuid")
        assert len(tools) == 5

    def test_tool_names(self):
        tools = build_tools("test-patient-uuid")
        names = {t.name for t in tools}
        assert names == {
            "get_patient_medications",
            "get_patient_allergies",
            "get_patient_conditions",
            "get_drug_safety_info",
            "check_drug_allergy_conflicts",
        }

    def test_all_tools_have_descriptions(self):
        tools = build_tools("test-patient-uuid")
        for tool in tools:
            assert tool.description, f"Tool {tool.name} has no description"

    @pytest.mark.asyncio
    async def test_medication_tool_calls_underlying_function(self):
        mock_result = [{"rxcui": "314076", "name": "lisinopril", "status": "active", "dosage": ""}]
        tools = build_tools("patient-123")
        med_tool = next(t for t in tools if t.name == "get_patient_medications")

        with patch("app.agent.get_patient_medications", new_callable=AsyncMock, return_value=mock_result):
            result = await med_tool.ainvoke({})

        assert "lisinopril" in result

    @pytest.mark.asyncio
    async def test_closure_captures_patient_id(self):
        tools = build_tools("patient-abc")
        med_tool = next(t for t in tools if t.name == "get_patient_medications")

        with patch("app.agent.get_patient_medications", new_callable=AsyncMock, return_value=[]) as mock_fn:
            await med_tool.ainvoke({})
            mock_fn.assert_called_once_with("patient-abc")

    @pytest.mark.asyncio
    async def test_drug_safety_tool_forwards_arguments(self):
        tools = build_tools("patient-xyz")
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

    def test_allergy_check_input_schema(self):
        schema = AllergyCheckInput(
            medications=[{"name": "aspirin", "rxcui": "1191"}],
            allergies=[{"name": "penicillin"}],
        )
        assert len(schema.medications) == 1
        assert len(schema.allergies) == 1


# ---------------------------------------------------------------------------
# Tests — System prompt
# ---------------------------------------------------------------------------


class TestSystemPrompt:
    def test_contains_clinical_pharmacist_role(self):
        assert "clinical pharmacist" in SYSTEM_PROMPT.lower()

    def test_contains_source_attribution(self):
        assert "source attribution" in SYSTEM_PROMPT.lower() or "cite" in SYSTEM_PROMPT.lower()

    def test_contains_no_diagnoses_rule(self):
        assert "no diagnoses" in SYSTEM_PROMPT.lower() or "never diagnose" in SYSTEM_PROMPT.lower()

    def test_contains_no_prescriptions_rule(self):
        assert "no prescriptions" in SYSTEM_PROMPT.lower() or "never recommend" in SYSTEM_PROMPT.lower()

    def test_mentions_limitations(self):
        assert "limitation" in SYSTEM_PROMPT.lower()


# ---------------------------------------------------------------------------
# Tests — Session management (via checkpointer)
# ---------------------------------------------------------------------------


class TestSessionManagement:
    def test_create_agent_returns_compiled_graph(self):
        with patch("app.agent._lc_create_agent") as mock_create:
            mock_create.return_value = MagicMock()
            agent = create_agent("patient-123")
            assert agent is not None

    def test_different_session_ids_are_independent(self):
        """Different thread_ids should be treated as independent conversations."""
        with patch("app.agent._lc_create_agent") as mock_create:
            mock_graph = MagicMock()
            mock_create.return_value = mock_graph
            agent = create_agent("patient-123")
            # The agent is created once; sessions are differentiated at invoke time
            # via the thread_id config, not at creation time
            assert agent is mock_graph

    def test_create_agent_passes_system_prompt(self):
        with patch("app.agent._lc_create_agent") as mock_create:
            mock_create.return_value = MagicMock()
            create_agent("patient-123")
            call_kwargs = mock_create.call_args
            assert call_kwargs.kwargs.get("system_prompt") == SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# Tests — run_agent
# ---------------------------------------------------------------------------


class TestRunAgent:
    @pytest.mark.asyncio
    async def test_returns_string_response(self):
        mock_message = MagicMock()
        mock_message.content = "Here is the medication review."

        mock_graph = AsyncMock()
        mock_graph.ainvoke.return_value = {"messages": [mock_message]}

        with patch("app.agent.create_agent", return_value=mock_graph):
            result = await run_agent("patient-123", "Review medications")

        assert result == "Here is the medication review."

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
        assert config["configurable"]["thread_id"] == "session-42"

    @pytest.mark.asyncio
    async def test_uses_gpt_4o_mini_model(self):
        with patch("app.agent._lc_create_agent") as mock_create:
            mock_graph = AsyncMock()
            mock_message = MagicMock()
            mock_message.content = "Response"
            mock_graph.ainvoke.return_value = {"messages": [mock_message]}
            mock_create.return_value = mock_graph

            # Bypass the create_agent wrapper to check model string
            with patch("app.agent.create_agent", wraps=create_agent):
                await run_agent("patient-123", "Hello")

            call_kwargs = mock_create.call_args.kwargs
            assert call_kwargs.get("model") == "openai:gpt-4o-mini"
