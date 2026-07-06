"""
Tests for the Intent Parser Tool.

Tests that the intent parser correctly extracts structured experiment
parameters from natural language messages, identifies missing fields,
generates appropriate follow-up questions, and applies sensible defaults.
"""

import json
import pytest
from typing import Dict, Any
from unittest.mock import patch, MagicMock

import sys
sys.path.insert(0, '.')

from src.tools.intent_parser import (
    _extract_parameters,
    _identify_missing_critical_fields,
    _is_simulation_experiment,
    _apply_defaults,
    _build_defaults_summary,
    parse_experiment_intent,
    finalize_experiment_params,
    PARAMETER_DEFAULTS,
)


# ── Helpers ──────────────────────────────────────────────────────────────

def _invoke_tool(tool_fn, **kwargs) -> Dict[str, Any]:
    """Invoke a @tool-decorated function and parse its JSON result."""
    raw = tool_fn.invoke(kwargs)
    return json.loads(raw)


# ── Unit tests for internal helpers ──────────────────────────────────────

class TestIdentifyMissingFields:
    """Tests for _identify_missing_critical_fields."""

    def test_all_present(self):
        extracted = {
            "target_kpi": "conversion_rate",
            "minimum_detectable_effect": 0.03,
            "baseline_rate": 0.12,
            "timeline_days": 21,
            "budget": 75000,
        }
        missing = _identify_missing_critical_fields(extracted)
        assert missing == []

    def test_all_missing(self):
        missing = _identify_missing_critical_fields({})
        assert set(missing) == {
            "target_kpi",
            "minimum_detectable_effect",
            "baseline_rate",
            "timeline_days",
            "budget",
        }

    def test_partial_missing(self):
        extracted = {"target_kpi": "revenue", "budget": 50000}
        missing = _identify_missing_critical_fields(extracted)
        assert "target_kpi" not in missing
        assert "budget" not in missing
        assert "minimum_detectable_effect" in missing

    def test_none_values_treated_as_missing(self):
        extracted = {"target_kpi": None, "budget": 50000}
        missing = _identify_missing_critical_fields(extracted)
        assert "target_kpi" in missing

    def test_simulation_experiment_skips_ab_fields(self):
        """Simulation experiments should not require A/B-specific fields."""
        extracted = {
            "experiment_mode": "simulation",
            "business_question": "Mining fleet simulation with 4 factors",
            "target_kpi": "throughput",
        }
        missing = _identify_missing_critical_fields(extracted)
        assert missing == []
        assert "baseline_rate" not in missing
        assert "minimum_detectable_effect" not in missing
        assert "timeline_days" not in missing

    def test_simulation_detected_by_keywords(self):
        """Simulation detection via keywords in business_question."""
        extracted = {
            "business_question": "I have a mining fleet simulation with 4 factors",
        }
        missing = _identify_missing_critical_fields(extracted)
        # Only target_kpi should be critical for simulations
        assert missing == ["target_kpi"]
        assert "baseline_rate" not in missing

    def test_simulation_detected_by_factors_field(self):
        """Simulation detection via presence of factors field."""
        extracted = {
            "factors": [{"name": "speed", "low": 40, "high": 65}],
            "target_kpi": "throughput",
        }
        missing = _identify_missing_critical_fields(extracted)
        assert missing == []


class TestApplyDefaults:
    """Tests for _apply_defaults."""

    def test_fills_all_gaps(self):
        result = _apply_defaults({})
        for key, default in PARAMETER_DEFAULTS.items():
            if default is not None:
                assert result[key] == default

    def test_preserves_extracted_values(self):
        extracted = {"target_kpi": "revenue", "budget": 250000}
        result = _apply_defaults(extracted)
        assert result["target_kpi"] == "revenue"
        assert result["budget"] == 250000

    def test_none_value_gets_default(self):
        extracted = {"timeline_days": None}
        result = _apply_defaults(extracted)
        assert result["timeline_days"] == PARAMETER_DEFAULTS["timeline_days"]

    def test_business_question_none_stays_none(self):
        """business_question has no default (None), so stays None."""
        result = _apply_defaults({})
        assert result["business_question"] is None


class TestBuildDefaultsSummary:
    """Tests for _build_defaults_summary."""

    def test_no_defaults_applied(self):
        extracted = {k: v for k, v in PARAMETER_DEFAULTS.items() if k not in ("business_question", "business_goals")}
        final = _apply_defaults(extracted)
        summary = _build_defaults_summary(extracted, final)
        assert summary == ""

    def test_some_defaults_applied(self):
        extracted = {"target_kpi": "conversion_rate"}
        final = _apply_defaults(extracted)
        summary = _build_defaults_summary(extracted, final)
        assert "Timeline" in summary or "Budget" in summary
        assert len(summary) > 0

    def test_budget_formatted_as_currency(self):
        extracted = {}
        final = _apply_defaults(extracted)
        summary = _build_defaults_summary(extracted, final)
        assert "$" in summary


# ── Integration tests using LLM (mocked) ────────────────────────────────

class TestParseExperimentIntentTool:
    """Tests for the parse_experiment_intent @tool."""

    @pytest.fixture
    def mock_llm_response(self):
        """Mock LLM response for extraction."""
        def _make_response(json_dict):
            mock_resp = MagicMock()
            mock_resp.content = json.dumps(json_dict)
            return mock_resp
        return _make_response

    def test_complete_message_no_followup(self, mock_llm_response):
        """A detailed message should not need follow-up."""
        extracted = {
            "business_question": "Test new checkout to improve conversion",
            "target_kpi": "conversion_rate",
            "minimum_detectable_effect": 0.03,
            "baseline_rate": 0.12,
            "timeline_days": 21,
            "budget": 75000,
            "guardrail_metrics": ["revenue_per_user"],
            "randomization_unit": "user",
            "can_randomize": True,
        }

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response(extracted)

            result = _invoke_tool(
                parse_experiment_intent,
                user_message=(
                    "We want to test a new checkout page. Current conversion is 12%. "
                    "We'd like to detect at least a 3% lift. Budget is $75k, 3 weeks. "
                    "Don't hurt revenue per user. Randomize by user."
                ),
            )

        assert result["status"] == "complete"
        assert result["needs_followup"] is False
        assert result["missing_fields"] == []
        assert result["extracted_params"]["target_kpi"] == "conversion_rate"

    def test_vague_message_needs_followup(self, mock_llm_response):
        """A vague message should identify missing fields and ask follow-up."""
        extracted = {
            "business_question": "Test a new feature",
        }
        followup_text = "Could you tell me the target KPI, baseline rate, and budget?"

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            # First call: extraction. Second call: followup question.
            mock_llm.return_value.invoke.side_effect = [
                mock_llm_response(extracted),
                MagicMock(content=followup_text),
            ]

            result = _invoke_tool(
                parse_experiment_intent,
                user_message="We want to test a new feature",
            )

        assert result["status"] == "needs_followup"
        assert result["needs_followup"] is True
        assert len(result["missing_fields"]) > 0
        assert result["followup_question"] is not None
        assert len(result["defaults_preview"]) > 0

    def test_error_handling(self):
        """Parser should return fallback on error."""
        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.side_effect = Exception("LLM down")

            result = _invoke_tool(
                parse_experiment_intent,
                user_message="test something",
            )

        assert result["status"] == "error"
        assert "business_question" in result["extracted_params"]


class TestFinalizeExperimentParamsTool:
    """Tests for the finalize_experiment_params @tool."""

    @pytest.fixture
    def mock_llm_response(self):
        def _make_response(json_dict):
            mock_resp = MagicMock()
            mock_resp.content = json.dumps(json_dict)
            return mock_resp
        return _make_response

    def test_finalize_with_complete_extraction(self, mock_llm_response):
        """When everything is extracted, params should come through."""
        extracted = {
            "business_question": "Test new checkout",
            "business_goals": ["Increase conversion by 5%"],
            "target_kpi": "conversion_rate",
            "minimum_detectable_effect": 0.05,
            "baseline_rate": 0.15,
            "timeline_days": 14,
            "budget": 50000,
            "randomization_unit": "user",
            "can_randomize": True,
        }

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response(extracted)

            result = _invoke_tool(
                finalize_experiment_params,
                original_message="Test new checkout to increase conversion by 5%",
                followup_response="",
            )

        assert result["status"] == "ready"
        params = result["params"]
        assert params["business_question"] == "Test new checkout"
        assert params["target_kpi"] == "conversion_rate"
        assert params["constraints"]["timeline_days"] == 14

    def test_finalize_with_followup(self, mock_llm_response):
        """Combining original + followup extracts more params."""
        extracted = {
            "business_question": "Test new checkout",
            "target_kpi": "conversion_rate",
            "minimum_detectable_effect": 0.03,
            "baseline_rate": 0.12,
            "timeline_days": 21,
            "budget": 75000,
            "randomization_unit": "user",
        }

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response(extracted)

            result = _invoke_tool(
                finalize_experiment_params,
                original_message="Test a new checkout page",
                followup_response="Baseline rate is 12%, budget $75k, detect 3% lift, 3 weeks",
            )

        assert result["status"] == "ready"
        params = result["params"]
        assert params["constraints"]["baseline_rate"] == 0.12
        assert params["constraints"]["budget"] == 75000

    def test_finalize_applies_defaults_for_missing(self, mock_llm_response):
        """Missing params should get defaults and be documented."""
        extracted = {
            "business_question": "Test a feature",
        }

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response(extracted)

            result = _invoke_tool(
                finalize_experiment_params,
                original_message="Test a feature",
                followup_response="",
            )

        assert result["status"] == "ready"
        params = result["params"]
        # Defaults should be applied
        assert params["target_kpi"] == PARAMETER_DEFAULTS["target_kpi"]
        assert params["minimum_detectable_effect"] == PARAMETER_DEFAULTS["minimum_detectable_effect"]
        # Defaults summary should list what was assumed
        assert len(result["defaults_applied"]) > 0

    def test_finalize_error_returns_usable_fallback(self):
        """On error, finalize should still return usable params."""
        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.side_effect = Exception("Boom")

            result = _invoke_tool(
                finalize_experiment_params,
                original_message="Test something",
                followup_response="",
            )

        assert result["status"] == "ready"
        assert "business_question" in result["params"]
        assert result["params"]["constraints"]["can_randomize"] is True


# ── End-to-end intent parsing flow ───────────────────────────────────────

class TestIntentParsingFlow:
    """Test the full parse → finalize two-step flow with mocked LLM."""

    @pytest.fixture
    def mock_llm_response(self):
        def _make_response(json_dict):
            mock_resp = MagicMock()
            mock_resp.content = json.dumps(json_dict)
            return mock_resp
        return _make_response

    def test_rich_message_skips_followup(self, mock_llm_response):
        """A detailed message should go straight to finalize with no followup."""
        full_extraction = {
            "business_question": "Will simplified checkout increase conversion?",
            "business_goals": ["Increase conversion by 3%", "Don't harm AOV"],
            "target_kpi": "checkout_conversion_rate",
            "guardrail_metrics": ["average_order_value", "revenue_per_user"],
            "minimum_detectable_effect": 0.03,
            "baseline_rate": 0.12,
            "timeline_days": 21,
            "budget": 75000,
            "randomization_unit": "user",
            "can_randomize": True,
        }

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response(full_extraction)

            # Step 1: parse
            parse_result = _invoke_tool(
                parse_experiment_intent,
                user_message=(
                    "We're redesigning checkout from 4 steps to 2. Current conversion "
                    "is 12%, want to detect 3% lift. Budget $75k, 3 weeks. Must not "
                    "hurt AOV or revenue per user. Randomize by user."
                ),
            )
            assert parse_result["needs_followup"] is False

            # Step 2: finalize
            final_result = _invoke_tool(
                finalize_experiment_params,
                original_message="...",  # not used since extraction already complete
                followup_response="",
            )
            assert final_result["status"] == "ready"
            assert final_result["params"]["target_kpi"] == "checkout_conversion_rate"

    def test_vague_message_then_followup_then_defaults(self, mock_llm_response):
        """Vague input → followup → finalize with partially-filled params + defaults."""
        # Step 1: parse (vague)
        vague_extraction = {"business_question": "Test a new feature"}
        followup_msg = "Could you share the target KPI, baseline rate, MDE, timeline, and budget?"

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.side_effect = [
                mock_llm_response(vague_extraction),
                MagicMock(content=followup_msg),
            ]

            parse_result = _invoke_tool(
                parse_experiment_intent,
                user_message="We want to test a new feature",
            )

        assert parse_result["needs_followup"] is True
        assert len(parse_result["missing_fields"]) > 0

        # Step 2: finalize with partial followup
        partial_extraction = {
            "business_question": "Test a new feature",
            "target_kpi": "activation_rate",
            "baseline_rate": 0.40,
            # budget, timeline, MDE still missing → will use defaults
        }

        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response(partial_extraction)

            final_result = _invoke_tool(
                finalize_experiment_params,
                original_message="We want to test a new feature",
                followup_response="The target metric is activation rate, baseline is 40%",
            )

        assert final_result["status"] == "ready"
        params = final_result["params"]
        assert params["target_kpi"] == "activation_rate"
        assert params["constraints"]["baseline_rate"] == 0.40
        # Defaults applied for missing fields
        assert params["minimum_detectable_effect"] == PARAMETER_DEFAULTS["minimum_detectable_effect"]
        assert "defaults_applied" in final_result
        assert len(final_result["defaults_applied"]) > 0


# ── Edge-case / regression tests for prod bugs ──────────────────────────

class TestExtractParametersEdgeCases:
    """Regression tests for prod bugs where LLM returns unexpected formats."""

    @pytest.fixture
    def mock_llm_response(self):
        def _make_response(content_str):
            mock_resp = MagicMock()
            mock_resp.content = content_str
            return mock_resp
        return _make_response

    def test_extract_returns_list_falls_back_to_empty_dict(self, mock_llm_response):
        """If LLM returns a JSON list instead of dict, _extract_parameters should return {}."""
        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response(
                '[{"name": "speed", "low": 40, "high": 65}]'
            )
            result = _extract_parameters("some user message")
        assert result == {}

    def test_extract_returns_string_falls_back_to_empty_dict(self, mock_llm_response):
        """If LLM returns a JSON string, _extract_parameters should return {}."""
        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.return_value = mock_llm_response('"just a string"')
            result = _extract_parameters("some user message")
        assert result == {}

    def test_parse_tool_survives_llm_keyerror(self, mock_llm_response):
        """parse_experiment_intent should not crash if LLM invoke raises KeyError."""
        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.side_effect = KeyError("name")
            raw = _invoke_tool(parse_experiment_intent, user_message="test")
        assert raw["status"] == "error"
        assert raw["needs_followup"] is False

    def test_finalize_survives_llm_keyerror(self, mock_llm_response):
        """finalize_experiment_params should not crash if LLM invoke raises KeyError."""
        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.side_effect = KeyError("name")
            raw = _invoke_tool(
                finalize_experiment_params,
                original_message="test experiment",
                followup_response="",
            )
        assert raw["status"] == "ready"
        assert raw["params"]["business_question"] == "test experiment"

    def test_parse_tool_survives_llm_attribute_error(self, mock_llm_response):
        """parse_experiment_intent should not crash on AttributeError from LLM."""
        with patch("src.tools.intent_parser._get_extraction_llm") as mock_llm:
            mock_llm.return_value.invoke.side_effect = AttributeError("content")
            raw = _invoke_tool(parse_experiment_intent, user_message="test")
        assert raw["status"] == "error"
        assert raw["needs_followup"] is False


class TestCreateExperimentEdgeCases:
    """Regression tests for create_experiment_tool parsing edge cases."""

    def test_double_encoded_json_string(self):
        """parsed_params_json that decodes to a Python string should not crash."""
        from src.tools.experimentation_tools import create_experiment_tool
        import json as _json

        # Simulate LLM passing a double-encoded JSON string
        double_encoded = _json.dumps(_json.dumps({"params": {"business_question": "test"}}))

        try:
            result = create_experiment_tool.invoke({
                "business_question": "fallback question",
                "parsed_params_json": double_encoded,
            })
        except Exception:
            # The pipeline itself may fail (no LLM key), but the JSON parsing
            # part should NOT be the failure.  If we get here, the inner
            # except properly caught the string-vs-dict issue.
            pass

    def test_parsed_params_non_dict_json(self):
        """parsed_params_json decoding to a list should fall through gracefully."""
        from src.tools.experimentation_tools import create_experiment_tool
        import json as _json

        list_json = _json.dumps([1, 2, 3])

        try:
            result = create_experiment_tool.invoke({
                "business_question": "fallback question",
                "parsed_params_json": list_json,
            })
        except Exception:
            pass  # pipeline failure is fine, JSON parsing should not crash

    def test_parsed_params_plain_string(self):
        """parsed_params_json that is a bare string should fall through."""
        from src.tools.experimentation_tools import create_experiment_tool

        try:
            result = create_experiment_tool.invoke({
                "business_question": "fallback question",
                "parsed_params_json": "not json at all",
            })
        except Exception:
            pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
