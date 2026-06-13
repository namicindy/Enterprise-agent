#  Multi-Modal Enterprise Agent

An autonomous AI agent that answers complex business questions by combining:
-  **Semantic search** over PDF documents (financial reports)
-  **SQL queries** over a structured database

---

##  Architecture

```
User question
        │
        ▼
  ┌─────────────┐
  │ LangGraph   │  ← ReAct Agent (thinks → acts → observes)
  │   Agent     │
  └──────┬──────┘
         │
    ┌────┴────┐
    │         │
    ▼         ▼
 Tool 1     Tool 2
 execute_   search_
  sql()    vector_db()
    │         │
    ▼         ▼
 SQLite     Qdrant
 (numbers) (PDF text)
```

---

##  Quick Start

### 1. Clone the repo
```bash
git clone https://github.com/YOUR_USERNAME/enterprise-agent.git
cd enterprise-agent
```

### 2. Configure the environment
```bash
cp .env.example .env
# Edit .env with your Google API key
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Start Qdrant (Vector DB) with Docker
```bash
docker run -p 6333:6333 qdrant/qdrant
```

### 5. Run the ETL pipeline (Phase 1)
```bash
python data/download_reports.py
python data/document_cleaner.py
python phase1_etl/etl_pipeline.py
```

### 6. Create the SQL database
```bash
python database/create_database.py
```

### 7. Run the agent (Phase 2)
```bash
python phase2_agent/run.py
```

### 8. Run the API (Phase 3)
```bash
python phase3_api/main.py
```

---

##  Project Structure

```
enterprise-agent/
├── data/
│   ├── raw/              # Original downloaded reports
│   ├── processed/        # Cleaned text
│   ├── download_reports.py
│   └── document_cleaner.py
├── phase1_etl/           # ETL pipeline → Qdrant
├── phase2_agent/          # LangGraph Agent
├── phase3_api/            # FastAPI + Docker
├── database/              # SQLite + creation script
├── Dockerfile
├── REPORT.md              # Architecture report
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## Team
- YETGWE TANKEU Naomi
- GUILAVOGUI Henry Pamphil 
