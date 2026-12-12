"""Deterministic adapter.

Produces real, structured outputs per specialisation so a full mission can run
end-to-end without an external LLM. This is the adapter used for CI and for
verifying the orchestration/verification machinery itself. It is deterministic:
the same input yields the same output (no randomness, no hidden state).

Every output is a plain structured dict that the pipeline genuinely consumes and
the verifier genuinely checks — nothing here is "pretend".
"""

from __future__ import annotations

from app.agents.base import AgentRuntimeAdapter, StepInput, StepResult

# Specialisations this adapter serves (document 07 §2).
_SPECIALISATIONS = {
    "interpreter",
    "context_collector",
    "planner",
    "researcher",
    "writer",
    "executor",
    "verifier",
    "evaluator",
}


class DeterministicAdapter(AgentRuntimeAdapter):
    name = "deterministic"

    def supports(self, capability: str) -> bool:
        return capability in _SPECIALISATIONS

    async def run_step(self, step: StepInput) -> StepResult:
        handler = _HANDLERS.get(step.specialization, _default)
        return handler(step)


def _default(step: StepInput) -> StepResult:
    return StepResult(output={"note": f"deterministic fallback for {step.specialization}"})


def _interpreter(step: StepInput) -> StepResult:
    intention = (step.context.get("raw_intention") or step.instruction).strip()
    return StepResult(
        output={
            "objective": intention,
            "ambiguities": _surface_ambiguities(intention),
        }
    )


def _context_collector(step: StepInput) -> StepResult:
    return StepResult(
        output={
            "context_items": [
                {
                    "kind": "observation",
                    "source": "deterministic",
                    "content": "No external context sources are configured.",
                }
            ]
        }
    )


def _planner(step: StepInput) -> StepResult:
    # A deterministic, sensible decomposition: research → draft.
    # (Verification is a separate, independent stage — not a planned task.)
    return StepResult(
        output={
            "tasks": [
                {"title": "Research context", "description": "Gather relevant context and evidence.", "requires": "researcher", "depends_on": []},
                {"title": "Draft the output", "description": "Produce the primary artifact.", "requires": "writer", "depends_on": ["0"]},
            ]
        }
    )


def _researcher(step: StepInput) -> StepResult:
    return StepResult(
        output={
            "findings": "Deterministic research findings (no external sources configured).",
            "evidence": [
                {
                    "kind": "observation",
                    "source": "deterministic",
                    "content": "Evidence item produced deterministically.",
                }
            ],
        }
    )


def _writer(step: StepInput) -> StepResult:
    return StepResult(
        output={
            "content": f"Draft produced for task: {step.instruction[:200]}",
            "artifact_kind": "document",
        }
    )


def _executor(step: StepInput) -> StepResult:
    return StepResult(output={"result": f"Executed: {step.instruction[:200]}"})


def _verifier(step: StepInput) -> StepResult:
    # The verifier checks the executor's output against the task requirement.
    execution = step.context.get("execution", {}) or {}
    result_text = str(
        execution.get("result") or execution.get("content") or execution.get("findings") or ""
    ).strip()
    required = (step.instruction or "").strip()
    # Non-empty output, and its first token matches the requirement's first token.
    passed = bool(result_text) and (
        bool(required) is False or required.split()[0].lower() in result_text.lower()
    )
    return StepResult(
        output={
            "verdict": "passed" if passed else "rejected",
            "findings": [
                {
                    "criterion": "output is non-empty and relevant",
                    "result": "pass" if passed else "fail",
                    "detail": "deterministic check",
                }
            ],
        }
    )


def _evaluator(step: StepInput) -> StepResult:
    proposal = step.context.get("proposal", {}) or {}
    has_evidence = bool(step.context.get("evidence_ids"))
    return StepResult(
        output={
            "verdict": "support" if (proposal and has_evidence) else "abstain",
            "rationale": "Proposal is evidence-backed." if has_evidence else "No evidence cited.",
        }
    )


def _surface_ambiguities(intention: str) -> list[str]:
    ambiguous_terms = ["some", "stuff", "things", "it", "later", "eventually"]
    found = []
    for word in intention.lower().split():
        if word in ambiguous_terms:
            found.append(f"Ambiguous term: '{word}'")
    return found[:3]


_HANDLERS = {
    "interpreter": _interpreter,
    "context_collector": _context_collector,
    "planner": _planner,
    "researcher": _researcher,
    "writer": _writer,
    "executor": _executor,
    "verifier": _verifier,
    "evaluator": _evaluator,
}
