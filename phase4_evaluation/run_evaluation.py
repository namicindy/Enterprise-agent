"""
run_evaluation.py
------------------
Phase 4: Evaluation script.

This script sends 5 test questions to the running FastAPI agent
(POST /ask), and saves the results (answer, cost, duration) to
evaluation_results.json.

WHY THESE 5 QUESTIONS?
They cover the 3 query types required by the assignment:
  - Q1, Q2 : pure SQL questions (numerical data)
  - Q3, Q4 : pure vector search questions (qualitative/textual data)
  - Q5     : combined SQL + Qdrant question (the "flagship" example
             from the assignment brief)

WHAT THIS SCRIPT DOES NOT DO:
It does NOT automatically grade Faithfulness / Answer Relevance.
RAGAS scoring in this project is done MANUALLY by reading each
answer and filling in REPORT.md, as explicitly allowed by the
assignment ("Manually grade the outputs").

USAGE:
    1. Make sure the API is running:
         python phase3_api/main.py
    2. In another terminal:
         python phase4_evaluation/run_evaluation.py
"""

import requests
import json
import os
import time

API_URL = "http://localhost:8000/ask"

#  The 5 test questions 
TEST_QUESTIONS = [
    {
        "id": 1,
        "type": "SQL only",
        "question": "What was Apple's total revenue in 2023?",
    },
    {
        "id": 2,
        "type": "SQL only",
        "question": "Which company had the highest net income in 2023? Give me the top 3.",
    },
    {
        "id": 3,
        "type": "Vector search only",
        "question": "What regulatory risks does Meta's 2023 annual report mention?",
    },
    {
        "id": 4,
        "type": "Vector search only",
        "question": "What does Apple's annual report say about supply chain risks related to Taiwan?",
    },
    {
        "id": 5,
        "type": "SQL + Vector search (combined)",
        "question": (
            "What was Amazon's hardware revenue in 2023, and what do "
            "their annual reports say about supply chain risks?"
        ),
    },
]


def run_evaluation():
    print(" Phase 4 — Running evaluation queries")
    print("=" * 60)
    print(f"Sending {len(TEST_QUESTIONS)} questions to {API_URL}\n")

    results = []
    total_cost = 0.0
    total_duration = 0.0

    for item in TEST_QUESTIONS:
        print(f"Q{item['id']} [{item['type']}]: {item['question']}")

        try:
            response = requests.post(
                API_URL,
                json={"question": item["question"]},
                timeout=120,
            )
            response.raise_for_status()
            data = response.json()

            answer   = data["answer"]
            cost     = data["cost_usd"]
            duration = data["duration_seconds"]

            total_cost     += cost
            total_duration += duration

            print(f"   Cost: ${cost:.6f} | Duration: {duration:.2f}s")
            print(f"  Answer preview: {answer[:150]}...\n")

            results.append({
                "id":       item["id"],
                "type":     item["type"],
                "question": item["question"],
                "answer":   answer,
                "cost_usd": cost,
                "duration_seconds": duration,
            })

        except requests.exceptions.ConnectionError:
            print("   ERROR: Could not connect to the API.")
            print("     Make sure it's running: python phase3_api/main.py")
            return
        except Exception as e:
            print(f"   ERROR: {e}\n")
            results.append({
                "id":       item["id"],
                "type":     item["type"],
                "question": item["question"],
                "answer":   f"ERROR: {e}",
                "cost_usd": 0.0,
                "duration_seconds": 0.0,
            })

        time.sleep(1)  # Small pause between requests

    #  Save results to JSON 
    output_path = os.path.join(os.path.dirname(__file__), "evaluation_results.json")
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump({
            "results": results,
            "summary": {
                "total_questions":   len(TEST_QUESTIONS),
                "total_cost_usd":    round(total_cost, 6),
                "avg_cost_usd":      round(total_cost / len(TEST_QUESTIONS), 6),
                "total_duration_s":  round(total_duration, 2),
                "avg_duration_s":    round(total_duration / len(TEST_QUESTIONS), 2),
                # FinOps metric required by the assignment:
                # "cost per 100 queries"
                "estimated_cost_per_100_queries": round(
                    (total_cost / len(TEST_QUESTIONS)) * 100, 4
                ),
            }
        }, f, indent=2, ensure_ascii=False)

    #  Summary 
    print("=" * 60)
    print(" Evaluation complete!")
    print(f"   Results saved to: {output_path}")
    print(f"\n Cost summary:")
    print(f"   Total cost (5 queries)        : ${total_cost:.6f}")
    print(f"   Average cost per query        : ${total_cost/len(TEST_QUESTIONS):.6f}")
    print(f"   Estimated cost per 100 queries: ${(total_cost/len(TEST_QUESTIONS))*100:.4f}")
    print(f"   Average duration per query    : {total_duration/len(TEST_QUESTIONS):.2f}s")
    print(f"\n Next step: open evaluation_results.json and fill in REPORT.md")
    print(f"   with Faithfulness / Answer Relevance scores for each answer.")


if __name__ == "__main__":
    run_evaluation()