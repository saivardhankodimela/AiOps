from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from eview import config
from eview.agents.state import AIOpsState, AgentDecision
from eview.agents.tools import clean_disk_logs, escalate_to_human
import os

# Initialize the LLM with structured output capabilities.  Model name is
# taken from config so you can swap in any Gemini version via environment
# variable (e.g. LLM_MODEL=gemini-1.5-mini).
llm = ChatGoogleGenerativeAI(
    model=config.LLM_MODEL,
    temperature=0,
    api_key=config.GEMINI_API_KEY,
)
structured_llm = llm.with_structured_output(AgentDecision)
whitelisted = [os.path.normcase(os.path.abspath(p)) for p in config.WHITELISTED_CLEANUP_PATHS]

def reasoning_node(state: AIOpsState):
    """Analyzes the anomaly using Gemini."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an expert AIOps AI. Review the telemetry and decide on remediation."),
        ("human", "Anomaly detected on {host}. Path: {path}. Used Space: {used_pct:.2f}%. Analyze root cause and recommend an action.")
    ])
    
    chain = prompt | structured_llm
    decision = chain.invoke(state["anomaly_data"])
    return {"decision": decision}

def policy_check_node(state: AIOpsState):
    """Validates the LLM's decision against hardcoded safety rules.

    This function now normalizes paths and logs its reasoning so you can see
    why a cleanup might be refused even though the model recommended it."""
    import os

    decision = state["decision"]
    is_safe = False

    print(f"received decision: ")
    print(f"rootcause: {decision.root_cause_hypothesis}")
    print(f"recommended_action: {decision.recommended_action}")
    print(f"target_path: {decision.target_path}")
    print(f"confidence_score: {decision.confidence_score}")
    print(f"checking if action is 'log_cleanup' and confidence {decision.confidence_score} >= {config.MINIMUM_CONFIDENCE_SCORE}")

    # check action and confidence first
    if decision.recommended_action == "log_cleanup" and decision.confidence_score >= config.MINIMUM_CONFIDENCE_SCORE:
        # normalize target path for comparison
        target = os.path.normcase(os.path.abspath(decision.target_path))
        print(f"[policy] comparing target {target} against whitelist {whitelisted}")
        if target in whitelisted:
            is_safe = True
            print(f"[policy node] approved :  ({decision.recommended_action}, {decision.confidence_score})")
        else:
            print(f"[policy node] rejected due to path not in whitelist :  ({decision.recommended_action}, {decision.confidence_score},{target})")
    else:
        print(f"[policy node] rejected :  ({decision.recommended_action}, {decision.confidence_score})")

    return {"is_safe_to_execute": is_safe}

def execution_node(state: AIOpsState):
    """Executes the tool based on the policy check."""
    decision = state["decision"]
    host = state["anomaly_data"]["host"]

    print(f"[execute] is_safe={state['is_safe_to_execute']}, recommended_action={decision.recommended_action}, target_path={decision.target_path}")
    try:
        if state["is_safe_to_execute"] :
            if state["decision"].recommended_action == "log_cleanup":
                result = clean_disk_logs.invoke({"host": host, "path": decision.target_path})
        else:
            result = escalate_to_human.invoke({
            "host": host, 
            "reason": f"Path {decision.target_path} action unauthorized."
            })
    except Exception as e:
        reason = f"[execute] Error occurred while executing clean_disk_logs: {e}"
        result = escalate_to_human.invoke({"host": host, "reason": reason})

    return {"execution_result": result}

# Build the Graph
workflow = StateGraph(AIOpsState)

workflow.add_node("reason", reasoning_node)
workflow.add_node("policy", policy_check_node)
workflow.add_node("execute", execution_node)

workflow.set_entry_point("reason")
workflow.add_edge("reason", "policy")
workflow.add_edge("policy", "execute")
workflow.add_edge("execute", END)

# Compile into a runnable application
aiops_graph = workflow.compile()