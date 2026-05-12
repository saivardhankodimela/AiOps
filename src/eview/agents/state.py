from typing import TypedDict, Optional, Annotated
from pydantic import BaseModel, Field
import operator

class AgentDecision(BaseModel):
    """Strict schema forcing Gemini to return actionable, structured data."""
    root_cause_hypothesis: str = Field(description="Brief explanation of the anomaly based on metrics and logs.")
    impact_assessment: str = Field(description="Potential impact on system availability.")
    recommended_action: str = Field(description="Must be exactly 'compress_to_gcs', 'kill_process', 'graceful_restart', 'none_detected', or 'escalate_to_human'.")
    confidence_score: float = Field(description="Confidence in the recommendation from 0.0 to 100.0.")
    target_path: str = Field(description="The filesystem path or service name needing remediation.")

class AIOpsState(TypedDict):
    """The state dictionary passed between LangGraph nodes."""
    anomaly_data: dict
    context_payload: str # Added to hold the InfluxDB logs + CPU + Traffic metrics
    decision: Optional[AgentDecision]
    is_safe_to_execute: bool
    execution_result: str
    past_actions: Annotated[list[str], operator.add]