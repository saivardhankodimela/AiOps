import asyncio
import os
from typing import TypedDict, List, Optional
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_google_vertexai import ChatVertexAI
from langchain_core.messages import HumanMessage, SystemMessage
import eview.config as config
from eview.agents.state import AgentDecision
from eview.agents.tools import compress_to_gcs, kill_process, graceful_restart
from eview.logger_config import setup_logger

logger = setup_logger("AgentGraph")

# --- STATE DEFINITION ---
class AIOpsState(TypedDict):
    anomaly: dict
    context_logs: str
    decision: Optional[str]
    reasoning: Optional[str]
    confidence: float
    execution_log: List[str]

# --- NODES ---

async def context_node(state: AIOpsState):
    """Refines context or summarizes logs before reasoning."""
    host = state["anomaly"]["host"]
    logger.info(f"  [Graph] Refining Context for {host}...")
    return {"execution_log": state["execution_log"] + ["Context refined."]}

async def reasoning_node(state: AIOpsState):
    """LLM reasons about the anomaly and selects a tool."""
    host = state["anomaly"]["host"]
    logger.info(f"  [Graph] Entering Reasoning Node for {host}...")
    
    # Initialize the correct LLM based on provider
    if config.LLM_PROVIDER == "vertex":
        llm = ChatVertexAI(
            model_name=config.LLM_MODEL,
            project=config.GOOGLE_CLOUD_PROJECT,
            location=config.GOOGLE_CLOUD_REGION
        )
    else:
        llm = ChatGoogleGenerativeAI(
            model=config.LLM_MODEL, 
            google_api_key=config.GEMINI_API_KEY
        )
    
    structured_llm = llm.with_structured_output(AgentDecision)
    
    system_prompt = f"""
    You are an Expert Site Reliability Engineer (SRE).
    Analyze the following anomaly and server logs to determine the root cause.
    Choose the best tool to fix it.
    
    Available Tools:
    - compress_to_gcs: Best for disk issues caused by old logs.
    - kill_process: Best for CPU spikes or duplicate processes.
    - graceful_restart: Best for memory leaks or stuck services.
    - none_detected: Select this if the metrics/logs show expected behavior (e.g. Cron job, database backup, or normal user traffic scaling).
    
    Rules:
    1. NEVER touch paths outside /data, /var, or /data2.
    2. If unsure, recommend 'escalate_to_human'.
    3. If you see a repetitive pattern or logs suggesting a scheduled job, use 'none_detected'.
    """
    
    user_prompt = f"""
    Anomaly: {state['anomaly']}
    Recent Logs:
    {state['context_logs']}
    """
    
    try:
        decision = await structured_llm.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ])
        logger.info(f"  [Graph] AI Decision Received: {decision.recommended_action}")
        return {
            "decision": decision.recommended_action,
            "reasoning": decision.root_cause_hypothesis,
            "confidence": decision.confidence_score,
            "execution_log": state["execution_log"] + [f"AI Decision: {decision.recommended_action}"]
        }
    except Exception as e:
        logger.error(f"  [Graph] LLM Error: {e}")
        return {
            "decision": "escalate_to_human",
            "reasoning": f"Critical Error: {str(e)}",
            "confidence": 0.0,
            "execution_log": state["execution_log"] + [f"LLM Error: {str(e)}"]
        }

async def policy_node(state: AIOpsState):
    """Zero-Trust Security Guardrail."""
    host = state["anomaly"]["host"]
    decision = state["decision"]
    logger.info(f"  [Graph] Entering Policy Node for {host}...")
    
    target_path = state["anomaly"].get("path", "/data")
    
    if not config.is_path_allowed(target_path):
        logger.warning(f"  [Policy] BLOCKED: Action on {target_path} is not in whitelist!")
        return {"decision": "SECURITY_BLOCKED", "execution_log": state["execution_log"] + ["Policy Violation: Path not allowed."]}
    
    # Execute tool
    result = "No action taken."
    if decision == "compress_to_gcs":
        result = await compress_to_gcs(host, target_path)
    elif decision == "kill_process":
        result = await kill_process(host, "dummy_pid")
    elif decision == "graceful_restart":
        result = await graceful_restart(host, "dummy_service")
        
    logger.info(f"  [Graph] Execution Result: {result}")
    return {"execution_log": state["execution_log"] + [f"Execution Result: {result}"]}

# --- GRAPH CONSTRUCTION ---
workflow = StateGraph(AIOpsState)

workflow.add_node("context", context_node)
workflow.add_node("reason", reasoning_node)
workflow.add_node("policy", policy_node)

workflow.set_entry_point("context")
workflow.add_edge("context", "reason")
workflow.add_edge("reason", "policy")
workflow.add_edge("policy", END)

app = workflow.compile()