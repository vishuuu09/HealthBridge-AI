"""HealthBridge AI - LangGraph multi-agent workflow for prior authorization validation."""

import asyncio
import json
from typing import Dict, Any, Optional, List, Annotated
import operator

from langgraph.graph import StateGraph, END
from langchain_openai import ChatAzureOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from typing_extensions import TypedDict

from app.core.config import settings
from app.rag import get_source_grounded_answer


# ===== Agent States =====

class AgentState(TypedDict, total=False):
    """Shared state across all agents in the workflow (LangGraph dict-based state)."""
    # Inputs
    request_id: str
    patient_id: int
    policy_id: Optional[int]
    requested_service: str
    clinical_indication: Optional[str]
    urgency_level: str

    # Agent outputs
    eligibility_assessment: Optional[Dict[str, Any]]
    policy_retrieval: Optional[Dict[str, Any]]
    documentation_validation: Optional[Dict[str, Any]]
    decision_support: Optional[Dict[str, Any]]

    # Final output
    coverage_analysis: Optional[Dict[str, Any]]
    missing_documentation: Optional[List[str]]
    status: str
    confidence_score: float


def _extract_json(content: str) -> Any:
    """Extract JSON from an LLM response, tolerating markdown fences."""
    text = content.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first fence line (```json or ```) and trailing fence
        start = 1 if lines[0].startswith("```") else 0
        end = len(lines)
        if lines[-1].strip().endswith("```"):
            end = len(lines) - 1
        text = "\n".join(lines[start:end]).strip()
    return json.loads(text)


# ===== Individual Agents =====

class EligibilityAgent:
    """Agent that assesses patient eligibility based on basic criteria."""

    def __init__(self, llm):
        self.llm = llm

    async def __call__(self, state: AgentState) -> Dict[str, Any]:
        """Assess eligibility. Returns a dict of state updates."""
        requested_service = state.get("requested_service", "")
        clinical_indication = state.get("clinical_indication") or "Not provided"
        urgency_level = state.get("urgency_level", "routine")

        prompt = f"""You are an eligibility assessor for a prior authorization system.

Patient context:
- Requested service: {requested_service}
- Clinical indication: {clinical_indication}
- Urgency level: {urgency_level}

Assess whether this request appears eligible for coverage based on typical insurance criteria.
Respond with ONLY a JSON object (no markdown, no explanation) with this exact shape:
{{"eligibility_score": <float 0.0-1.0>, "factors": [<string>...], "red_flags": [<string>...]}}"""

        messages = [
            SystemMessage(content="You are a helpful insurance eligibility assessor. Always respond with valid JSON only."),
            HumanMessage(content=prompt),
        ]

        try:
            response = await self.llm.ainvoke(messages)
            eligibility = _extract_json(response.content)
        except Exception:
            eligibility = {}

        if not isinstance(eligibility, dict):
            eligibility = {}

        return {
            "eligibility_assessment": {
                "eligibility_score": float(eligibility.get("eligibility_score", 0.5)),
                "factors": list(eligibility.get("factors", [])),
                "red_flags": list(eligibility.get("red_flags", [])),
            }
        }


class PolicyRetrievalAgent:
    """Agent that retrieves relevant policy clauses using RAG."""

    def __init__(self, llm):
        self.llm = llm

    async def __call__(self, state: AgentState) -> Dict[str, Any]:
        """Retrieve relevant policy clauses. Returns a dict of state updates."""
        if not state.get("policy_id"):
            return {
                "policy_retrieval": {
                    "clauses": "",
                    "source": "no_policy_specified",
                    "confidence": 0.0,
                    "citations": [],
                }
            }

        requested_service = state.get("requested_service", "")
        clinical_indication = state.get("clinical_indication") or "Not provided"
        urgency_level = state.get("urgency_level", "routine")

        question = f"""Policy review for: {requested_service}
Clinical indication: {clinical_indication}
Urgency: {urgency_level}

What are the coverage requirements, limitations, and exclusions for this service
in the insurance policy? Provide specific clause references."""

        rag_result = await get_source_grounded_answer(question, n_context_chunks=3)

        retrieved = rag_result.get("retrieved_chunks", 0)
        return {
            "policy_retrieval": {
                "clauses": rag_result.get("context", ""),
                "source": "chromadb_rag",
                "confidence": min(retrieved / 3.0, 1.0),
                "citations": rag_result.get("citations", []),
            }
        }


class DocumentationValidationAgent:
    """Agent that identifies missing clinical documentation."""

    def __init__(self, llm):
        self.llm = llm

    async def __call__(self, state: AgentState) -> Dict[str, Any]:
        """Validate required documentation. Returns a dict of state updates."""
        eligibility = state.get("eligibility_assessment") or {}
        requested_service = state.get("requested_service", "")
        clinical_indication = state.get("clinical_indication") or "Not provided"
        urgency_level = state.get("urgency_level", "routine")

        prompt = f"""You are a documentation validation reviewer for prior authorizations.

Requested service: {requested_service}
Clinical indication: {clinical_indication}
Urgency level: {urgency_level}
Eligibility score: {eligibility.get("eligibility_score", 0.5)}

Based on the service and indication, identify what clinical documentation is typically
required but may be missing. Consider:
1. Standard clinical notes required
2. Supporting diagnostics
3. Provider signatures
4. Medical necessity documentation

Respond with ONLY a JSON array of missing documentation item strings, e.g.:
["item one", "item two"]
Use an empty array [] if sufficient documentation is typically available."""

        messages = [
            SystemMessage(content="You are a documentation validation specialist. Always respond with valid JSON only."),
            HumanMessage(content=prompt),
        ]

        try:
            response = await self.llm.ainvoke(messages)
            missing_docs = _extract_json(response.content)
        except Exception:
            missing_docs = None

        if not isinstance(missing_docs, list):
            missing_docs = []

        return {
            "documentation_validation": {
                "missing_items": missing_docs,
                "total_items": len(missing_docs),
            },
            "missing_documentation": missing_docs,
        }


class DecisionSupportAgent:
    """Agent that provides decision support and recommendations."""

    def __init__(self, llm):
        self.llm = llm

    async def __call__(self, state: AgentState) -> Dict[str, Any]:
        """Provide decision support. Returns a dict of state updates."""
        eligibility = state.get("eligibility_assessment") or {}
        policy_retrieval = state.get("policy_retrieval") or {}
        documentation = state.get("documentation_validation") or {}

        eligibility_score = float(eligibility.get("eligibility_score", 0.5))
        policy_confidence = float(policy_retrieval.get("confidence", 0.0))
        missing_docs = documentation.get("missing_items", [])
        missing_docs_count = len(missing_docs)

        # Calculate overall confidence
        confidence_score = round(
            (eligibility_score * 0.4 + policy_confidence * 0.3 +
             max(0.0, 1.0 - missing_docs_count * 0.1) * 0.3), 2
        )

        # Build decision support
        reasons = []
        if eligibility_score >= 0.8:
            reasons.append("High eligibility score based on clinical criteria")
        if policy_confidence >= 0.7:
            reasons.append("Policy coverage clearly supports this service")
        if missing_docs_count > 0:
            reasons.append(f"{missing_docs_count} documentation gaps identified")

        # Determine recommended action
        if confidence_score >= 0.8 and missing_docs_count == 0:
            recommended_action = "approve"
            rationale = "Strong coverage with complete documentation"
            status = "approved"
        elif confidence_score >= 0.6:
            recommended_action = "approve_with_conditions"
            rationale = "Coverage acceptable, conditions address documentation gaps"
            status = "under_review"
        elif missing_docs_count <= 2:
            recommended_action = "request_additional_docs"
            rationale = "Some documentation missing, can be resolved"
            status = "under_review"
        else:
            recommended_action = "escalate_to_human"
            rationale = "Multiple gaps or low confidence - human review required"
            status = "under_review"

        decision_support = {
            "confidence_score": confidence_score,
            "recommended_action": recommended_action,
            "rationale": rationale,
            "reasons": reasons,
            "eligibility_score": eligibility_score,
            "policy_coverage_confidence": policy_confidence,
            "missing_documentation_count": missing_docs_count,
        }

        coverage_analysis = {
            "eligibility_assessment": eligibility,
            "policy_retrieval": {
                "clauses": policy_retrieval.get("clauses", ""),
                "citations": policy_retrieval.get("citations", []),
                "source": policy_retrieval.get("source"),
            },
            "documentation_validation": documentation,
            "confidence_score": confidence_score,
            "recommended_action": recommended_action,
            "rationale": rationale,
        }

        return {
            "decision_support": decision_support,
            "coverage_analysis": coverage_analysis,
            "confidence_score": confidence_score,
            "status": status,
        }


# ===== Workflow Construction =====

_llm_instance = None


def _get_llm():
    """Get or create the LLM instance. Returns None if Azure OpenAI is not configured."""
    global _llm_instance
    if _llm_instance is not None:
        return _llm_instance

    if not settings.AZURE_OPENAI_API_KEY or not settings.AZURE_OPENAI_ENDPOINT:
        return None

    _llm_instance = ChatAzureOpenAI(
        azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_key=settings.AZURE_OPENAI_API_KEY,
        azure_deployment=settings.AZURE_OPENAI_DEPLOYMENT_NAME,
        api_version=settings.AZURE_OPENAI_API_VERSION,
        temperature=0.3,
    )
    return _llm_instance


def create_validation_workflow() -> StateGraph:
    """Create and compile the LangGraph multi-agent workflow."""

    llm = _get_llm()

    # Create state graph
    workflow = StateGraph(AgentState)

    # Add agents as nodes
    workflow.add_node("eligibility", EligibilityAgent(llm))
    workflow.add_node("policy_retrieval", PolicyRetrievalAgent(llm))
    workflow.add_node("documentation_validation", DocumentationValidationAgent(llm))
    workflow.add_node("decision_support", DecisionSupportAgent(llm))

    # Set entry point
    workflow.set_entry_point("eligibility")

    # Add edges - sequential flow
    workflow.add_edge("eligibility", "policy_retrieval")
    workflow.add_edge("policy_retrieval", "documentation_validation")
    workflow.add_edge("documentation_validation", "decision_support")
    workflow.add_edge("decision_support", END)

    # Compile the graph
    compiled_workflow = workflow.compile()

    return compiled_workflow


async def run_validation_workflow(
    request_id: str,
    patient_id: int,
    policy_id: Optional[int],
    requested_service: str,
    clinical_indication: Optional[str],
    urgency_level: str,
) -> Dict[str, Any]:
    """Run the full multi-agent validation workflow.

    This is the main entry point that orchestrates all agents
    and returns the final analysis.
    """

    # Create and compile workflow
    workflow = create_validation_workflow()

    # Initialize state
    initial_state: AgentState = {
        "request_id": request_id,
        "patient_id": patient_id,
        "policy_id": policy_id,
        "requested_service": requested_service,
        "clinical_indication": clinical_indication,
        "urgency_level": urgency_level,
        "status": "in_progress",
    }

    # Run the workflow
    final_state = await workflow.ainvoke(initial_state)

    # Build result
    result = {
        "request_id": request_id,
        "coverage_analysis": final_state.get("coverage_analysis") or {},
        "missing_documentation": final_state.get("missing_documentation") or [],
        "decision_support": final_state.get("decision_support") or {},
        "status": final_state.get("status", "under_review"),
        "confidence_score": final_state.get("confidence_score", 0.0),
    }

    return result
