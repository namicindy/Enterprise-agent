"""
main.py
-------
FastAPI API — Phase 3 of the project.

Exposes the LangGraph agent (Phase 2) as a REST API.

ENDPOINTS:
  GET  /          → Simple home page (confirms the API is running)
  GET  /health    → Health check (for Hugging Face / monitoring)
  POST /ask       → Ask the agent a question

USAGE EXAMPLE:
  curl -X POST http://localhost:8000/ask \\
       -H "Content-Type: application/json" \\
       -d '{"question": "What was Apple's revenue in 2023?"}'

RESPONSE:
  {
    "answer": "Apple generated $383.3 billion in revenue in 2023...",
    "cost_usd": 0.002088,
    "question": "What was Apple's revenue in 2023?"
  }
"""

import os
import sys
import time
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Allow importing agent.py from phase2_agent/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "phase2_agent"))

from agent import build_agent, ask_agent

#  Logging configuration 
# The assignment requires logging the FinOps cost of each request
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("enterprise-agent")



# PYDANTIC MODELS: request/response structure


class QuestionRequest(BaseModel):
    """Structure of the POST /ask request"""
    question: str = Field(
        ...,
        description="The question in natural language",
        examples=["What was Apple's total revenue in 2023?"]
    )


class AnswerResponse(BaseModel):
    """Structure of the API response"""
    question:        str
    answer:          str
    cost_usd:        float
    duration_seconds: float



# FASTAPI APPLICATION INITIALIZATION

app = FastAPI(
    title="Enterprise Multi-Modal Agent API",
    description=(
        "REST API for querying an AI agent that combines SQL queries "
        "(financial data) and vector search (annual report PDFs)."
    ),
    version="1.0.0",
)

# CORS: allows calling the API from any frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# The agent is built ONCE at startup 
# (rebuilding it on every request would be far too slow)
logger.info(" Initializing LangGraph agent...")
agent = build_agent()
logger.info(" Agent ready!")



# ENDPOINTS


@app.get("/")
def root():
    """
    Home page — confirms the API is running.
    """
    return {
        "service": "Enterprise Multi-Modal Agent API",
        "status":  "running",
        "endpoints": {
            "POST /ask":    "Ask the agent a question",
            "GET  /health": "Check the service status",
        }
    }


@app.get("/health")
def health_check():
    """
    Health check — used by Hugging Face Spaces / Docker
    to verify the service is alive.
    """
    return {"status": "healthy"}


@app.post("/ask", response_model=AnswerResponse)
def ask(request: QuestionRequest):
    """
    MAIN ENTRY POINT: asks the agent a question.

    FLOW:
    1. Receives the question as JSON
    2. Runs the LangGraph agent (which may use SQL + Qdrant)
    3. Measures execution time and token cost
    4. Logs everything to the terminal (FinOps tracking required by the assignment)
    5. Returns the formatted response

    Args:
        request: { "question": "..." }

    Returns:
        { "question": ..., "answer": ..., "cost_usd": ..., "duration_seconds": ... }
    """
    question = request.question.strip()

    if not question:
        raise HTTPException(status_code=400, detail="The question cannot be empty.")

    logger.info(f" New request: '{question}'")

    start_time = time.time()

    try:
        # Call the agent (reuses the already-built graph)
        from langchain_core.messages import HumanMessage
        from agent import extract_text

        initial_state = {
            "messages":   [HumanMessage(content=question)],
            "token_cost": 0.0,
        }

        final_state = agent.invoke(initial_state)

        answer = extract_text(final_state["messages"][-1].content)
        cost   = final_state.get("token_cost", 0.0)

    except Exception as e:
        logger.error(f" Error while processing: {e}")
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")

    duration = time.time() - start_time

    #  FINOPS LOG (required by the assignment: "calculate and log the
    #    exact Token Cost of every agentic loop execution in the terminal/logs") 
    logger.info(
        f" Cost: ${cost:.6f} |   Duration: {duration:.2f}s | "
        f" Estimated cost per 100 requests: ${cost * 100:.4f}"
    )

    return AnswerResponse(
        question=question,
        answer=answer,
        cost_usd=round(cost, 6),
        duration_seconds=round(duration, 2),
    )



# ENTRY POINT (to run with `python main.py` in dev mode)


if __name__ == "__main__":
    import uvicorn
    # host="0.0.0.0": required for Docker / Hugging Face Spaces
    uvicorn.run(app, host="0.0.0.0", port=8000)