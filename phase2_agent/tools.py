"""
tools.py
--------
The 2 tools the LangGraph agent can use to answer questions.

TOOL 1: execute_sql()
  → Runs a SQL query against the SQLite database (numerical data)
  → E.g.: "SELECT SUM(revenue) FROM revenues WHERE company='Apple'"
  → Includes an error-recovery loop (required by the assignment)

TOOL 2: search_vector_db()
  → Searches for relevant passages in the PDFs (Qdrant)
  → Uses Pydantic to extract metadata filters from the question
  → E.g.: "Apple supply chain risk" → filter on company="Apple"

WHY TWO TOOLS?
  - SQLite = STRUCTURED data (precise numbers, calculations)
  - Qdrant = UNSTRUCTURED data (text, context, explanations)
  A complete business question often needs both.
"""

import os
import re
import sqlite3
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

load_dotenv()  # Load variables from the .env file

#  Configuration 
BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
DB_PATH     = os.path.join(BASE_DIR, "..", "database", "financial_data.db")
QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", 6333))
COLLECTION  = os.getenv("QDRANT_COLLECTION", "enterprise_docs")
EMBED_MODEL = "all-MiniLM-L6-v2"

# Load the embedding model only once (avoids reloading on every call)
_embedding_model = None

def get_embedding_model():
    """Loads the model once and reuses it (singleton)."""
    global _embedding_model
    if _embedding_model is None:
        print("   [Loading embedding model...]")
        _embedding_model = SentenceTransformer(EMBED_MODEL)
    return _embedding_model



# TOOL 1: execute_sql


def execute_sql(query: str) -> str:
    """
    Executes a SQL query against the SQLite financial database.

    AVAILABLE TABLES:
      - companies     : id, name, ticker, sector, country
      - revenues      : company_id, year, quarter, total_revenue,
                        hardware_revenue, software_revenue,
                        services_revenue, net_income
      - risk_factors  : company_id, year, category, description, severity

    ERROR-RECOVERY LOOP (required by the assignment):
      If the SQL query is invalid, the function returns a DESCRIPTIVE
      error message. LangGraph then gives this message back to the
      agent, which corrects its query and retries automatically.
      This is the "Lab 4 error recovery loop".

    Args:
        query: The SQL query to execute

    Returns:
        The formatted results as text, or a descriptive error message
    """
    print(f"\n    [SQL TOOL] Executing:\n      {query}")

    # Security: forbid queries that modify the database
    # The agent should only READ data, not modify it
    dangerous_keywords = ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER", "CREATE"]
    query_upper = query.upper()
    for keyword in dangerous_keywords:
        if keyword in query_upper:
            return (f"SECURITY ERROR: The query contains '{keyword}' "
                    f"which is not allowed. Use SELECT only.")

    try:
        # Connect to SQLite
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row  # Allows accessing columns by name
        cursor = conn.cursor()

        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            return "The query returned no results."

        # Format the results as readable text
        columns = rows[0].keys()
        result_lines = [" | ".join(str(columns[i]) for i in range(len(columns)))]
        result_lines.append("-" * 60)

        for row in rows:
            result_lines.append(" | ".join(str(row[i]) for i in range(len(row))))

        result = "\n".join(result_lines)
        print(f"    {len(rows)} row(s) returned")
        return result

    except sqlite3.OperationalError as e:
        # ERROR-RECOVERY LOOP: descriptive message so the agent can self-correct
        error_msg = (
            f"SQL ERROR: {str(e)}\n"
            f"Your query was: {query}\n"
            f"Correction hints:\n"
            f"  - Check table names: companies, revenues, risk_factors\n"
            f"  - Check column names with: SELECT * FROM companies LIMIT 1\n"
            f"  - To join tables: JOIN companies c ON r.company_id = c.id"
        )
        print(f"    SQL error: {e}")
        return error_msg

    except Exception as e:
        return f"UNEXPECTED ERROR: {str(e)}"



# PYDANTIC MODEL for search filters


class SearchFilters(BaseModel):
    """
    Pydantic structure used to extract filters from the user's question.

    WHY PYDANTIC?
    The assignment asks to use Instructor/Pydantic to extract STRICT
    filters before running the vector search.

    Example:
      Question: "What risks did Apple mention in 2023?"
      → Pydantic extracts: company_name="Apple", year=2023

    This lets us avoid searching through ALL documents, and instead
    only search Apple's 2023 documents → more precise results.
    """
    company_name: Optional[str] = Field(
        default=None,
        description="Company name mentioned in the question (Apple, Microsoft, Google, Amazon, Meta)"
    )
    year: Optional[int] = Field(
        default=None,
        description="Year mentioned in the question (2022 or 2023)"
    )
    topic: str = Field(
        description="Main search topic in English (e.g. 'supply chain risk', 'revenue growth')"
    )


def extract_filters_from_question(question: str) -> SearchFilters:
    """
    Extracts metadata filters from a natural-language question.

    We use simple rules (regex) to detect:
    - The company name
    - A year

    In a more advanced version, we'd use Instructor + LLM for a more
    robust extraction. Here we keep it simple and easy to explain.

    Args:
        question: The natural-language question

    Returns:
        A SearchFilters object with the detected filters
    """
    question_lower = question.lower()

    # Detect the mentioned company
    company_map = {
        "apple": "Apple",
        "microsoft": "Microsoft",
        "google": "Google",
        "alphabet": "Google",
        "amazon": "Amazon",
        "meta": "Meta",
        "facebook": "Meta",
    }
    detected_company = None
    for keyword, company in company_map.items():
        if keyword in question_lower:
            detected_company = company
            break

    # Detect the year (2022, 2023, or 2024)
    year_match = re.search(r'\b(2022|2023|2024)\b', question)
    detected_year = int(year_match.group(1)) if year_match else None

    # The topic = the question itself (for the semantic search)
    topic = question

    return SearchFilters(
        company_name=detected_company,
        year=detected_year,
        topic=topic,
    )



# TOOL 2: search_vector_db


def search_vector_db(question: str, n_results: int = 4) -> str:
    """
    Searches for relevant passages in the PDF annual reports via Qdrant.

    HOW IT WORKS:
    1. Extracts filters from the question (company, year) using Pydantic
    2. Converts the question into a vector (embedding)
    3. Searches Qdrant for the most similar chunks
    4. Returns the found passages along with their source

    Args:
        question  : The natural-language question
        n_results : Number of passages to return (default: 4)

    Returns:
        The relevant passages formatted with their source
    """
    print(f"\n    [QDRANT TOOL] Searching: '{question[:60]}...'")

    # Step 1: Extract filters using Pydantic
    filters = extract_filters_from_question(question)
    print(f"    Detected filters: company={filters.company_name}, year={filters.year}")

    try:
        # Step 2: Connect to Qdrant
        client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT, timeout=15)

        # Step 3: Convert the question into a vector
        model = get_embedding_model()
        query_vector = model.encode(filters.topic).tolist()

        # Step 4: Build Qdrant filters if a company/year was detected
        from qdrant_client.models import Filter, FieldCondition, MatchValue, MatchAny

        qdrant_filter = None
        conditions = []

        if filters.company_name:
            conditions.append(
                FieldCondition(
                    key="company_name",
                    match=MatchValue(value=filters.company_name)
                )
            )

        if filters.year:
            conditions.append(
                FieldCondition(
                    key="year",
                    match=MatchValue(value=filters.year)
                )
            )

        if conditions:
            from qdrant_client.models import Filter as QFilter
            qdrant_filter = QFilter(must=conditions)

        # Step 5: Search Qdrant
        try:
            results = client.query_points(
                collection_name=COLLECTION,
                query=query_vector,
                query_filter=qdrant_filter,
                limit=n_results,
            ).points
        except Exception:
            # Fallback for older Qdrant client API
            results = client.search(
                collection_name=COLLECTION,
                query_vector=query_vector,
                query_filter=qdrant_filter,
                limit=n_results,
            )

        if not results:
            return (f"No results found for '{question}' "
                    f"with filters company={filters.company_name}, year={filters.year}.\n"
                    f"Try a more general question without specifying a company.")

        # Step 6: Format the results
        output_lines = [f"Search results for: '{question}'\n"]

        for i, result in enumerate(results, 1):
            payload = result.payload
            source = f"{payload.get('company_name','?')} {payload.get('year','?')} (10-K)"
            score = result.score
            text = payload.get("text", "")

            output_lines.append(f"[Source {i}: {source} | Relevance: {score:.3f}]")
            output_lines.append(text)
            output_lines.append("")  # blank line between results

        print(f"    {len(results)} passages found")
        return "\n".join(output_lines)

    except Exception as e:
        return (f"ERROR connecting to Qdrant: {str(e)}\n"
                f"Make sure Qdrant is running on {QDRANT_HOST}:{QDRANT_PORT}\n"
                f"Command: docker run -p 6333:6333 qdrant/qdrant")



# QUICK TEST (runs if this file is executed directly)

if __name__ == "__main__":
    print(" Testing tools\n")

    print("=" * 50)
    print("TEST 1: execute_sql")
    print("=" * 50)
    result = execute_sql("""
        SELECT c.name, SUM(r.total_revenue) as annual_revenue
        FROM revenues r
        JOIN companies c ON r.company_id = c.id
        WHERE r.year = 2023
        GROUP BY c.name
        ORDER BY annual_revenue DESC
    """)
    print(result)

    print("\n" + "=" * 50)
    print("TEST 2: execute_sql with an error (test recovery loop)")
    print("=" * 50)
    result = execute_sql("SELECT * FROM wrong_table")
    print(result)

    print("\n" + "=" * 50)
    print("TEST 3: search_vector_db")
    print("=" * 50)
    result = search_vector_db("What are the supply chain risks for Amazon in 2023?")
    print(result[:500] + "...")