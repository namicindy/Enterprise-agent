"""
agent.py
--------
The LangGraph ReAct agent — the core of Phase 2.

WHAT IS A REACT AGENT?
ReAct = Reasoning + Acting

The agent follows a loop:
  1. THINK   → "To answer this, I need to know the total revenue. I'll use SQL."
  2. ACT     → Calls execute_sql("SELECT SUM(revenue)...")
  3. OBSERVE → Reads the result: "Amazon: $638 billion"
  4. THINK   → "Now I'll search for the risks in the PDFs."
  5. ACT     → Calls search_vector_db("Amazon supply chain risk 2023")
  6. OBSERVE → Reads the relevant passages
  7. ANSWER  → Formulates a complete answer

WHAT IS LANGGRAPH?
LangGraph is a framework for building agents as state graphs
(state machines). Each node in the graph is a step in the agent's
reasoning. The edges define the transitions.

OUR AGENT'S GRAPH:
  [START]
     │
     ▼
  [agent]  ← The LLM thinks and decides which action to take
     │
  ┌──┴──────────────┐
  │ has tool calls? │
  └──┬──────────────┘
     │ YES              NO → [END]
     ▼
  [tools]  ← Executes the chosen tool (SQL or Qdrant)
     │
     └──→ back to [agent] (new iteration)
"""

import os
from typing import Annotated
from dotenv import load_dotenv

# LangGraph 
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

# LangChain 
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from typing_extensions import TypedDict

# Our tools 
from tools import execute_sql, search_vector_db

load_dotenv()


# STEP 1: Define the graph state


class AgentState(TypedDict):
    """
    The agent's state = what it "remembers" between each node of the graph.

    messages : the list of all exchanged messages (human + agent + tools)
               Annotated[list, add_messages] means LangGraph APPENDS
               new messages to the list (doesn't replace it)

    token_cost : total cost in tokens for this session
                 (required by the assignment for FinOps tracking)
    """
    messages:   Annotated[list, add_messages]
    token_cost: float



# STEP 2: Wrap the tools for LangChain


@tool
def sql_tool(query: str) -> str:
    """
    Executes a SQL query against the financial database.
    Use this tool to get precise figures: revenues, profits,
    comparisons between companies or between years.

    Available tables:
    - companies     : id, name, ticker, sector, country
    - revenues      : company_id, year, quarter, total_revenue,
                      hardware_revenue, software_revenue,
                      services_revenue, net_income
    - risk_factors  : company_id, year, category, description, severity

    Example: SELECT c.name, SUM(r.total_revenue) FROM revenues r
             JOIN companies c ON r.company_id = c.id
             WHERE r.year = 2023 GROUP BY c.name
    """
    return execute_sql(query)


@tool
def vector_search_tool(question: str) -> str:
    """
    Searches for qualitative information in the annual reports (10-K).
    Use this tool to find explanations, risks, strategy, or textual
    context coming from the PDFs.

    Example usages:
    - "Apple supply chain risks 2023"
    - "Microsoft Azure growth strategy"
    - "Amazon regulatory challenges"
    - "Meta metaverse investment losses"
    """
    return search_vector_db(question)


# List of tools available to the agent
TOOLS = [sql_tool, vector_search_tool]



# STEP 3: Configure the LLM (Gemini)


def create_llm():
    """
    Creates and configures the Gemini model.

    WHY WE USE GEMINI:
    - Free via Google AI Studio (free API key)
    - Compatible with LangChain via langchain-google-genai
    - Supports tool calling natively
    """
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError(
            "GOOGLE_API_KEY missing!\n"
            "Create a .env file with: GOOGLE_API_KEY=your_key\n"
            "Get a free key at: https://aistudio.google.com"
        )

    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",   # Stable model available (gemini-1.5/2.0 are retired)
        google_api_key=api_key,
        temperature=0,              # 0 = deterministic responses (not creative)
        max_tokens=2048,
    )

    # Bind the tools to the LLM
    # Now Gemini knows it can call sql_tool and vector_search_tool
    return llm.bind_tools(TOOLS)


def extract_text(content) -> str:
    """
    Extracts readable text from a LangChain message's .content.

    WITH GEMINI 2.5, .content IS NOT ALWAYS A STRING.
    It can be:
      - a plain string: "Hello"
      - a list of blocks: [{"type": "text", "text": "Hello", "extras": {...}}]
      - a mixed list including "thinking" blocks that should be ignored

    This function handles ALL these cases and always returns a clean string.
    """
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                # Keep only "text" blocks, ignore "thinking" etc.
                if block.get("type") == "text" and "text" in block:
                    parts.append(block["text"])
        return "\n".join(parts).strip()

    return str(content) if content else ""



# STEP 4: Define the graph nodes


# System prompt: permanent instructions given to the agent
SYSTEM_PROMPT = """You are an expert financial analyst agent. You help executives
understand the performance and risks of major tech companies.

You have access to two tools:
1. sql_tool           → for NUMERICAL data (revenue, profit, comparisons)
2. vector_search_tool → for TEXTUAL CONTEXT (risks, strategy, explanations from PDFs)

IMPORTANT RULES:
- For any question involving numbers → use sql_tool FIRST
- For explanations/context → use vector_search_tool
- For complex questions → use BOTH tools
- If a tool returns a SQL ERROR, fix your query and try again
- ALWAYS answer in English, clearly and in a structured way
- Always cite your sources (e.g. "According to Apple's 2023 report...")

EXAMPLE OF A GOOD ANSWER:
"According to the database, Apple generated $383.3 billion in revenue in 2023.
According to Apple's 2023 annual report, the main supply chain risks include
dependency on TSMC for A-series chips..."
"""


def agent_node(state: AgentState) -> dict:
    """
    Main node: the LLM thinks and decides what to do.

    This node receives the current state (all messages) and returns
    either a tool call or a final answer.

    TOKEN COUNTING (FinOps):
    Gemini returns usage information (input/output tokens).
    We accumulate the total cost for the FinOps report.
    """
    llm = create_llm()

    # Prepare the messages: System + history
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]

    # Call the LLM
    response = llm.invoke(messages)

    # Compute the token cost
    # Gemini 2.5 Flash: $0.30 per million input tokens, $2.50 per million output tokens
    cost = 0.0
    if hasattr(response, 'usage_metadata') and response.usage_metadata:
        input_tokens  = response.usage_metadata.get('input_tokens', 0)
        output_tokens = response.usage_metadata.get('output_tokens', 0)
        cost = (input_tokens * 0.30 + output_tokens * 2.50) / 1_000_000
        print(f"\n    Tokens: {input_tokens} in + {output_tokens} out "
              f"= ${cost:.6f}")

    current_cost = state.get("token_cost", 0.0)

    return {
        "messages":   [response],
        "token_cost": current_cost + cost,
    }



# STEP 5: Build the LangGraph graph


def build_agent():
    """
    Builds and compiles the agent's LangGraph graph.

    GRAPH STRUCTURE:
      START → agent_node → tools_condition → tools_node → agent_node → ...
                                           ↘ END (if no tool was called)

    tools_condition is a LangGraph helper function that checks
    whether the last message contains a tool call.
    If yes → go to tools_node
    If no  → go to END (final answer)
    """
    # Create the graph with our state
    graph = StateGraph(AgentState)

    # Add the nodes
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(TOOLS))  # ToolNode executes tools automatically

    # Define the entry point
    graph.set_entry_point("agent")

    # Add the transitions
    # tools_condition checks if the agent wants to use a tool
    graph.add_conditional_edges(
        "agent",
        tools_condition,  # LangGraph function: returns "tools" or END
    )

    # After a tool runs → go back to the agent to analyze the result
    graph.add_edge("tools", "agent")

    # Compile the graph
    return graph.compile()



# MAIN FUNCTION: ask the agent a question


def ask_agent(question: str, agent=None) -> str:
    """
    Asks the agent a question and returns its answer.

    Args:
        question : The question in natural language
        agent    : The compiled graph (created if not provided)

    Returns:
        The agent's final answer
    """
    if agent is None:
        agent = build_agent()

    print(f"\n{'='*60}")
    print(f" Question: {question}")
    print(f"{'='*60}")

    # Initial state: just the user's question
    initial_state = {
        "messages":   [HumanMessage(content=question)],
        "token_cost": 0.0,
    }

    # Run the agent
    final_state = agent.invoke(initial_state)

    # Extract the final answer (agent's last message)
    # extract_text() handles the case where .content is a list of blocks (Gemini 2.5)
    total_cost   = final_state.get("token_cost", 0.0)
    final_answer = extract_text(final_state["messages"][-1].content)

    if not final_answer:
        final_answer = "(The agent did not produce a final text answer.)"

    print(f"\n{'─'*60}")
    print(f" Agent's answer:")
    print(f"{'─'*60}")
    print(final_answer)
    print(f"\n Total cost of this request: ${total_cost:.6f}")

    return final_answer



# DIRECT TEST

if __name__ == "__main__":
    print(" Starting the LangGraph agent\n")

    # Build the agent once
    agent = build_agent()

    # Simple test question
    ask_agent(
        "What was Amazon's total revenue in 2023? "
        "And what supply chain risks do their reports mention?",
        agent=agent
    )