"""
run.py
------
Agent demonstration script — use this for the presentation.

Run this script to see the agent answer 3 business questions
that use both tools (SQL + Qdrant).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from agent import build_agent, ask_agent

def main():
    print(" Enterprise Agent — Phase 2 Demo")
    print("=" * 60)
    print("The agent will use SQL + Qdrant to answer.\n")

    # Build the agent once
    agent = build_agent()

    # Question 1: SQL only 
    ask_agent(
        "Which company had the highest total revenue in 2023? "
        "Give me the top 3.",
        agent=agent
    )

    print("\n" + "=" * 60 + "\n")

    #  Question 2: Qdrant only 
    ask_agent(
        "What are the main regulatory risks mentioned in "
        "Meta's 2023 annual report?",
        agent=agent
    )

    print("\n" + "=" * 60 + "\n")

    # Question 3: SQL + Qdrant combined 
    # This is the "flagship" question of the project — exactly like
    # the example given in the assignment
    ask_agent(
        "What was Amazon's hardware revenue in 2023, "
        "and what do their annual reports say about supply chain risks?",
        agent=agent
    )


if __name__ == "__main__":
    main()