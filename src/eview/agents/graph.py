import os
import re
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from eview import config
from eview.agents.state import AIOpsState, AgentDecision
from eview.agents.tools import compress_to_gcs, kill_process, graceful_restart, escalate_to_human
from eview.ingestion import fetch_recent_logs_from_influx

llm = ChatGoogleGenerativeAI(
    model=config.LLM_MODEL,
    temperature=0,
    api_key=config.GEMINI_API_KEY,
)
structured_llm = llm.with_structured_output(AgentDecision)
whitelisted = [os.path.normcase(os.path.abspath(p)) for p in config.WHITELISTED_CLEANUP_PATHS]

async def context_builder_node(state: AIOpsState):
    """Fetches InfluxDB logs to provide context for the LLM."""
    host = state["anomaly_data"]["host"]
    path = state["anomaly_data"].get("path", "N/A")
    metric = state["anomaly_data"].get("metric", "disk")
    # For spike-centric windowing, we need T_spike
    t_spike = state["anomaly_data"].get("_time", "")
    
    # Fetch logs based on anomaly type
    logs = fetch_recent_logs_from_influx(host, path, context_type=metric, t_spike=t_spike)
    
    # Bundle into a string payload
    context_payload = f"--- RECENT LOGS AROUND {t_spike} FROM INFLUXDB ---\n{logs}\n---------------------------------"
    
    return {"context_payload": context_payload}

async def reasoning_node(state: AIOpsState):
    """Analyzes the anomaly using Gemini."""
    past_actions = state.get("past_actions", [])
    past_actions_str = ", ".join(past_actions) if past_actions else "None"

    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an autonomous AIOps agent. Analyze the metrics and logs to determine the root cause. We do NOT have network RPS metrics, so you must rely on logs to distinguish between healthy traffic (successful transactions) and a system crash (timeouts/deadlocks). Recommend one of: 'compress_to_gcs', 'kill_process', 'graceful_restart', or 'escalate_to_human'. IMPORTANT: You have already attempted these actions: {past_actions}. Do NOT repeat them. If all reasonable options have been tried, recommend 'escalate_to_human'."),
        ("human", "Anomaly detected on {host}.\nMetrics: {anomaly_data}\n\nContext:\n{context_payload}")
    ])
    
    chain = prompt | structured_llm
    
    # Format the input variables explicitly
    input_data = {
        "host": state["anomaly_data"]["host"],
        "anomaly_data": str(state["anomaly_data"]),
        "context_payload": state["context_payload"],
        "past_actions": past_actions_str
    }
    
    decision = await chain.ainvoke(input_data)
    return {"decision": decision}

async def policy_check_node(state: AIOpsState):
    """Validates the LLM's decision against hardcoded safety rules."""
    decision = state["decision"]
    host = state["anomaly_data"]["host"]
    is_safe = False

    print(f"\n[Policy Node] AI Recommended Action: {decision.recommended_action}")
    print(f"[Policy Node] Confidence: {decision.confidence_score}")
    print(f"[Policy Node] RCA: {decision.root_cause_hypothesis}")

    if decision.confidence_score >= config.MINIMUM_CONFIDENCE_SCORE:
        # Zero-Trust Policy Engine
        # Guardrail 0: Regex check
        target = decision.target_path
        if not re.match(r'^[\w\-\.\/\\ ]+$', target) and decision.recommended_action != "escalate_to_human":
            print(f"[Policy Node] SECURITY VIOLATION. Target '{target}' contains invalid characters.")
            decision.recommended_action = "escalate_to_human"
        
        # Guardrail 0.5: Blacklist check
        elif any(bl in target.lower() for bl in config.BLACKLIST):
            print(f"[Policy Node] SECURITY VIOLATION. Target '{target}' is blacklisted.")
            decision.recommended_action = "escalate_to_human"
        
        # Guardrail 1: Infinite Loop Prevention (Memory)
        elif decision.recommended_action in state.get("past_actions", []):
            print(f"[Policy Node] REJECTED. Action {decision.recommended_action} was already attempted recently. Systemic failure detected.")
            decision.recommended_action = "escalate_to_human" # Force escalation
        
        # Guardrail 2: Whitelist for disk
        elif decision.recommended_action == "compress_to_gcs":
            target_path = os.path.normcase(os.path.abspath(target))
            if target_path in whitelisted:
                is_safe = True
            else:
                print(f"[Policy Node] REJECTED. Target {target_path} is not in whitelist.")
        
        # Guardrail 3: Process actions are generally allowed in local dev mode
        elif decision.recommended_action in ["kill_process", "graceful_restart"]:
            is_safe = True
            
        elif decision.recommended_action == "escalate_to_human":
            is_safe = True
            
    return {"is_safe_to_execute": is_safe, "decision": decision}

async def execution_node(state: AIOpsState):
    """Executes the tool based on the policy check."""
    decision = state["decision"]
    host = state["anomaly_data"]["host"]
    action_to_save = decision.recommended_action

    if state["is_safe_to_execute"]:
        if decision.recommended_action == "compress_to_gcs":
            result = await compress_to_gcs.ainvoke({"host": host, "path": decision.target_path})
        elif decision.recommended_action == "kill_process":
            result = await kill_process.ainvoke({"host": host, "process_name": decision.target_path})
        elif decision.recommended_action == "graceful_restart":
            result = await graceful_restart.ainvoke({"host": host, "service_name": decision.target_path})
        else:
            result = await escalate_to_human.ainvoke({"host": host, "reason": "AI confidence too low or escalation chosen."})
    else:
        result = await escalate_to_human.ainvoke({"host": host, "reason": f"Policy rejected action: {decision.recommended_action}"})

    return {"execution_result": result, "past_actions": [action_to_save]}

# Build the Graph
workflow = StateGraph(AIOpsState)

workflow.add_node("context", context_builder_node)
workflow.add_node("reason", reasoning_node)
workflow.add_node("policy", policy_check_node)
workflow.add_node("execute", execution_node)

workflow.set_entry_point("context")
workflow.add_edge("context", "reason")
workflow.add_edge("reason", "policy")
workflow.add_edge("policy", "execute")
workflow.add_edge("execute", END)

memory = MemorySaver()
aiops_graph = workflow.compile(checkpointer=memory)