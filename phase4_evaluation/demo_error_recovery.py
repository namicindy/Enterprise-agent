"""
demo_error_recovery.py
-----------------------
Phase 4 demo script — for the video recording.

The assignment explicitly requires showing the agent
"recovering from an error" (SQL error-recovery loop from Lab 4).

This script asks a question that is LIKELY to make the LLM write
a slightly wrong SQL query on its first attempt (using a column or
table name that doesn't exist), so the terminal visibly shows:

  1. The agent's first (incorrect) SQL query
  2. The descriptive error message returned by execute_sql()
  3. The agent's corrected SQL query on the second attempt
  4. The final correct answer

USAGE (for recording):
    1. Make sure Qdrant is running
    2. python phase4_evaluation/demo_error_recovery.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "phase2_agent"))

from agent import build_agent, ask_agent


def main():
    print("🎬 DEMO — SQL error-recovery loop")
    print("=" * 60)
    print("This question is designed to make the agent's first SQL")
    print("attempt fail, then self-correct (Lab 4 requirement).\n")

    agent = build_agent()

    # This question references "profit" and "growth" — concepts that
    # don't exist as column names (the real columns are net_income,
    # total_revenue). The LLM commonly guesses a column name like
    # "profit_margin" or "revenue_growth" on the first try, triggering
    # execute_sql()'s "ERROR SQL: no such column" message, which the
    # agent then reads and corrects.
    ask_agent(
        "Compare the profit margins of Apple and Microsoft for 2023, "
        "and tell me which one had better revenue growth compared to 2022."
    )


if __name__ == "__main__":
    main()