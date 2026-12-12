"""PydanticAI adapter (LLM-backed agent steps).

This adapter is the real LLM path. It is intentionally thin and isolated so the
rest of the system never imports PydanticAI types (ADR-004).

IMPORTANT — verify at deployment (document 03 §2.3, ADR-004):
PydanticAI shipped a breaking v2.0 in June 2026 (`result_type` -> `output_type`,
`system_prompt` -> `instructions`, `run()` result attributes changed). This
adapter is written against the v1 API surface and uses a single, clearly marked
integration point (`_call_model`) so it can be adapted to the exact installed
version. Pin the version in requirements before enabling this adapter.

The adapter is only functional when:
  1. `pydantic_ai` is installed, and
  2. `LLM_PROVIDER`/`LLM_MODEL`/`LLM_API_KEY` are configured.
Otherwise `run_step` raises a clear error — it never silently fakes output.
"""

from __future__ import annotations

import json
import re

from app.agents.base import AgentRuntimeAdapter, StepInput, StepResult
from app.config import settings

_SYSTEM_PROMPTS = {
    "interpreter": (
        "You interpret a user intention into a clear objective. "
        "Return ONLY a JSON object: {\"objective\": string, \"ambiguities\": [string]}."
    ),
    "planner": (
        "You decompose an objective into a task list. Return ONLY JSON: "
        "{\"tasks\": [{\"title\": string, \"description\": string, "
        "\"requires\": string, \"depends_on\": [int]}]}."
    ),
    "researcher": (
        "You research a topic and report findings with evidence. Return ONLY JSON: "
        "{\"findings\": string, \"evidence\": [{\"kind\": string, \"source\": string, \"content\": string}]}."
    ),
    "writer": (
        "You draft a document. Return ONLY JSON: "
        "{\"content\": string, \"artifact_kind\": string}."
    ),
    "executor": (
        "You execute the given action and report the result. Return ONLY JSON: "
        "{\"result\": string}."
    ),
    "verifier": (
        "You independently verify an execution against its requirement. Return ONLY JSON: "
        "{\"verdict\": \"passed\"|\"rejected\", \"findings\": [{\"criterion\": string, \"result\": \"pass\"|\"fail\", \"detail\": string}]}."
    ),
    "evaluator": (
        "You independently evaluate a proposal. Return ONLY JSON: "
        "{\"verdict\": \"support\"|\"oppose\"|\"abstain\", \"rationale\": string}."
    ),
}


class PydanticAIAgentAdapter(AgentRuntimeAdapter):
    name = "pydanticai"

    def supports(self, capability: str) -> bool:
        return capability in _SYSTEM_PROMPTS

    async def run_step(self, step: StepInput) -> StepResult:
        if not settings.llm_api_key:
            return StepResult(
                output={},
                error="PydanticAI adapter requires LLM_API_KEY (configure at deployment).",
            )

        system_prompt = _SYSTEM_PROMPTS.get(step.specialization)
        if system_prompt is None:
            return StepResult(
                output={},
                error=f"PydanticAI adapter does not support specialisation '{step.specialization}'.",
            )

        prompt = _build_prompt(step)
        raw = await self._call_model(system_prompt, prompt)
        if raw is None:
            return StepResult(output={}, error="Model returned no output.")

        parsed = _parse_json(raw)
        if parsed is None:
            return StepResult(output={"content": raw}, error=None)

        return StepResult(output=parsed)

    async def _call_model(self, system_prompt: str, prompt: str) -> str | None:
        """Single integration point against PydanticAI.

        Verify the exact API against the installed version here (v1 vs v2).
        """
        try:
            from pydantic_ai import Agent  # type: ignore[import-not-found]
        except ImportError:
            raise RuntimeError(
                "pydantic_ai is not installed. Install it (pinned) to use the "
                "PydanticAI adapter, or use the deterministic adapter."
            ) from None

        agent = Agent(
            model=_model_ref(),
            system_prompt=system_prompt,
        )
        result = await agent.run(prompt)
        # v1: result.output is the text. Fall back to str(result.data) if needed.
        return getattr(result, "output", None) or str(getattr(result, "data", "") or "")


def _model_ref() -> str:
    """Provider-prefixed model reference from settings."""
    provider = settings.llm_provider.strip()
    model = settings.llm_model.strip() or "gpt-4o-mini"
    if provider:
        return f"{provider}:{model}"
    return model


def _build_prompt(step: StepInput) -> str:
    parts = [f"Instruction: {step.instruction}"]
    if step.context:
        parts.append(f"Context: {json.dumps(step.context, default=str)}")
    return "\n".join(parts)


def _parse_json(text: str) -> dict | None:
    text = text.strip()
    # Strip markdown code fences if present.
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, ValueError):
        return None
