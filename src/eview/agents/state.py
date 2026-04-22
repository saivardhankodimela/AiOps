from typing import TypedDict, Optional
from pydantic import BaseModel, Field

class AgentDecision(BaseModel):
    """Strict schema forcing Gemini to return actionable, structured data."""
    root_cause_hypothesis: str = Field(description="Brief explanation of the anomaly.")
    impact_assessment: str = Field(description="Potential impact on system availability.")
    recommended_action: str = Field(description="Must be exactly 'log_cleanup' or 'alert_only'.")
    confidence_score: float = Field(description="Confidence in the recommendation from 0.0 to 100.0.")
    target_path: str = Field(description="The filesystem path needing remediation.")

class AIOpsState(TypedDict):
    """The state dictionary passed between LangGraph nodes."""
    anomaly_data: dict
    decision: Optional[AgentDecision]
    is_safe_to_execute: bool
    execution_result: str