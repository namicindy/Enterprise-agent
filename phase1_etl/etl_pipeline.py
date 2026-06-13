"""
etl_pipeline.py
---------------
Full ETL pipeline for Phase 1 of the project.

ETL = Extract, Transform, Load
  - Extract   : read the cleaned text files (data/processed/)
  - Transform : split into chunks + create embeddings (vectors)
  - Load      : insert into Qdrant (vector database)

WHY A VECTOR DATABASE?
An LLM can't read 150 pages at once (context limit).
Solution: we split documents into small pieces (chunks), convert
each chunk into a numerical vector (embedding), and when the agent
asks a question, we search for the chunks that are most SIMILAR
to the question (cosine similarity search).

WHAT THIS SCRIPT PRODUCES:
A Qdrant collection "enterprise_docs" containing N vectors,
each with its metadata:
  {
    "vector": [0.23, -0.45, 0.87, ...],   ← 384 dimensions
    "payload": {
      "text":         "iPhone revenue was $200.6 billion...",
      "company_name": "Apple",
      "ticker":       "AAPL",
      "year":         2023,
      "source":       "SEC EDGAR 10-K",
      "chunk_index":  4,
      "filename":     "apple_2023.txt"
    }
  }
"""

import os
import json
from tqdm import tqdm  # Progress bar in the terminal

#  Semantic chunking (LangChain) 
from langchain_text_splitters import RecursiveCharacterTextSplitter

#  Embeddings (HuggingFace) 
from sentence_transformers import SentenceTransformer

#  Vector database (Qdrant) 
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
)

#  Configuration 
BASE_DIR       = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
PROCESSED_DIR  = os.path.join(BASE_DIR, "processed")
METADATA_PATH  = os.path.join(BASE_DIR, "raw", "metadata.json")

# Qdrant runs in Docker on port 6333
QDRANT_HOST       = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT       = int(os.getenv("QDRANT_PORT", 6333))
COLLECTION_NAME   = os.getenv("QDRANT_COLLECTION", "enterprise_docs")

# HuggingFace model used to create the embeddings
# all-MiniLM-L6-v2: lightweight (80MB), fast, 384 dimensions
# This is exactly the model recommended by the assignment
EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# Chunk sizes
# chunk_size    : max 800 characters per chunk (~120 words)
# chunk_overlap : 100 characters of overlap between chunks
#   → avoids cutting an idea across two chunks
CHUNK_SIZE    = 800
CHUNK_OVERLAP = 100



# STEP 1: EXTRACT — Read the files and their metadata


def load_documents() -> list[dict]:
    """
    Reads all cleaned files from data/processed/.
    Associates each file with its metadata (company, year, ticker).

    Returns:
        List of dicts:
        [
          {"text": "...", "company_name": "Apple", "year": 2023, ...},
          ...
        ]
    """
    # Load metadata (created by download_reports.py)
    metadata_map = {}
    if os.path.exists(METADATA_PATH):
        with open(METADATA_PATH, 'r') as f:
            metadata_list = json.load(f)
        metadata_map = {m["filename"]: m for m in metadata_list}

    documents = []
    txt_files = [f for f in sorted(os.listdir(PROCESSED_DIR)) if f.endswith(".txt")]

    if not txt_files:
        raise FileNotFoundError(
            f"No .txt files found in {PROCESSED_DIR}\n"
            "First run: python data/document_cleaner.py"
        )

    print(f" {len(txt_files)} documents found in data/processed/\n")

    for filename in txt_files:
        filepath = os.path.join(PROCESSED_DIR, filename)

        with open(filepath, 'r', encoding='utf-8') as f:
            text = f.read()

        # Get metadata if available
        meta = metadata_map.get(filename, {})

        # If no metadata, infer it from the filename
        # E.g.: "apple_2023.txt" → company="Apple", year=2023
        if not meta:
            parts = filename.replace(".txt", "").split("_")
            meta = {
                "company_name": parts[0].capitalize() if parts else "Unknown",
                "year":         int(parts[1]) if len(parts) > 1 else 0,
                "ticker":       "",
                "source":       "SEC EDGAR 10-K",
            }

        documents.append({
            "filename":     filename,
            "text":         text,
            "company_name": meta.get("company_name", "Unknown"),
            "ticker":       meta.get("ticker", ""),
            "year":         meta.get("year", 0),
            "source":       meta.get("source", "SEC EDGAR 10-K"),
        })

        print(f"   {filename:30s} — {len(text):,} characters "
              f"({meta.get('company_name','?')}, {meta.get('year','?')})")

    return documents



# STEP 2A: TRANSFORM — Semantic chunking


def chunk_documents(documents: list[dict]) -> list[dict]:
    """
    Splits each document into small pieces (chunks).

    WE USE RecursiveCharacterTextSplitter BECAUSE IT'S "SEMANTIC":
    it tries to split in this order of priority:
      1. On a double line break (\\n\\n) → respects paragraphs
      2. On a single line break (\\n)
      3. On a sentence boundary (". ")
      4. On a space
      5. As a last resort only: a hard cut by characters

    DIFFERENCE WITH A FIXED-SIZE CHUNK:
    Fixed: "Apple reported total net sales of $383.3 billion in fisc" ← cut mid-word!
    Semantic: "Apple reported total net sales of $383.3 billion in fiscal year 2023,
               compared to $394.3 billion in fiscal year 2022." ← complete sentence 

    Returns:
        List of chunks with their metadata attached
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        # Separator order: from most semantic to most brutal
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
    )

    all_chunks = []

    print(f"\n  Splitting into chunks (max size: {CHUNK_SIZE} chars, "
          f"overlap: {CHUNK_OVERLAP} chars)")

    for doc in documents:
        # Split the document's text
        chunks = splitter.split_text(doc["text"])

        # Filter out chunks that are too short (less than 50 chars = residual noise)
        chunks = [c for c in chunks if len(c.strip()) >= 50]

        # Attach metadata to each chunk
        for i, chunk_text in enumerate(chunks):
            all_chunks.append({
                # The chunk's text (what gets searched)
                "text": chunk_text.strip(),

                # Structured metadata (the "JSON metadata" required by the assignment)
                # This metadata allows filtering search results,
                # e.g. "search only in Apple's 2023 documents"
                "company_name": doc["company_name"],
                "ticker":       doc["ticker"],
                "year":         doc["year"],
                "source":       doc["source"],
                "filename":     doc["filename"],
                "chunk_index":  i,
                "total_chunks": len(chunks),
            })

        print(f"  {doc['filename']:30s} → {len(chunks):3d} chunks")

    print(f"\n   Total: {len(all_chunks)} chunks for {len(documents)} documents")
    return all_chunks



# STEP 2B: TRANSFORM — Create the embeddings


def create_embeddings(chunks: list[dict]) -> list[dict]:
    """
    Converts each chunk's text into a numerical vector (embedding).

    WHAT IS AN EMBEDDING?
    It's a mathematical representation of the MEANING of a text.
    Similar texts will have vectors that are close in vector space.

    Example:
    "Apple iPhone revenue 2023"  → [0.23, -0.45, 0.87, ...]
    "Apple smartphone sales"     → [0.24, -0.43, 0.85, ...]  ← close!
    "Amazon logistics risk"      → [-0.67, 0.12, -0.34, ...] ← far away

    The all-MiniLM-L6-v2 model:
    - Produces 384-dimension vectors
    - Downloaded automatically from HuggingFace (~80 MB)
    - Runs locally (no external API needed)
    - Perfect for a demonstration project

    Returns:
        The chunks with an "embedding" field added
    """
    print(f"\n Loading embedding model: {EMBEDDING_MODEL}")
    print("   (First run: downloads ~80MB from HuggingFace)")

    model = SentenceTransformer(EMBEDDING_MODEL)

    print(f"    Model loaded — vector dimension: "
          f"{model.get_sentence_embedding_dimension()}")

    # Extract all texts for batch processing
    # (faster than processing chunk by chunk)
    texts = [chunk["text"] for chunk in chunks]

    print(f"\n Creating embeddings for {len(texts)} chunks...")
    print("   (This can take 1-2 minutes depending on your machine)")

    # encode() converts the texts into vectors
    # show_progress_bar=True displays a progress bar
    embeddings = model.encode(
        texts,
        show_progress_bar=True,
        batch_size=32,          # Process 32 chunks at a time
        convert_to_numpy=True,  # numpy format for Qdrant
    )

    # Attach each embedding to its chunk
    for i, chunk in enumerate(chunks):
        chunk["embedding"] = embeddings[i].tolist()  # numpy → Python list

    print(f"\n   {len(embeddings)} embeddings created "
          f"(dimension: {len(embeddings[0])})")

    return chunks



# STEP 3: LOAD — Insert into Qdrant


def setup_qdrant_collection(client: QdrantClient, vector_size: int):
    """
    Creates the Qdrant collection if it doesn't exist yet.

    A QDRANT COLLECTION = a "table" in a vector database.

    Important parameters:
    - vector_size : dimension of the vectors (384 for all-MiniLM-L6-v2)
    - distance    : similarity calculation method
      * COSINE   : measures the angle between two vectors (best for text)
      * EUCLID   : Euclidean distance (for images)
      * DOT      : dot product
    """
    # Check if the collection already exists
    existing = [c.name for c in client.get_collections().collections]

    if COLLECTION_NAME in existing:
        print(f"    Collection '{COLLECTION_NAME}' already exists — deleting and recreating")
        client.delete_collection(COLLECTION_NAME)

    # Create the collection
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(
            size=vector_size,         # 384 dimensions
            distance=Distance.COSINE, # Cosine similarity for text
        ),
    )

    print(f"   Collection '{COLLECTION_NAME}' created "
          f"({vector_size}-dimensional vectors, COSINE distance)")


def insert_into_qdrant(chunks: list[dict]):
    """
    Inserts all chunks (vectors + metadata) into Qdrant.

    STRUCTURE OF A QDRANT POINT:
    PointStruct(
        id      = unique identifier (integer)
        vector  = the embedding vector [0.23, -0.45, ...]
        payload = JSON metadata (company, year, original text...)
    )

    The payload = what the assignment calls "structured JSON metadata".
    It's thanks to this that we can filter:
    "search only in Apple's 2023 documents"
    """
    print(f"\n  Connecting to Qdrant ({QDRANT_HOST}:{QDRANT_PORT})...")

    try:
        client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT, timeout=30)
        # Verify the connection
        client.get_collections()
        print("   Connection successful!")
    except Exception as e:
        print(f"   Could not connect to Qdrant: {e}")
        print("\n   Start Qdrant with Docker first:")
        print("     docker run -p 6333:6333 qdrant/qdrant")
        return

    # Vector size (384 for all-MiniLM-L6-v2)
    vector_size = len(chunks[0]["embedding"])

    # Create/recreate the collection
    setup_qdrant_collection(client, vector_size)

    # Prepare the points to insert
    points = []
    for i, chunk in enumerate(chunks):
        points.append(
            PointStruct(
                id=i,  # Unique ID for each point

                vector=chunk["embedding"],  # The numerical vector

                # The payload = JSON metadata attached to the vector
                # This is what gets returned when we run a search
                payload={
                    "text":         chunk["text"],         # Original chunk text
                    "company_name": chunk["company_name"], # "Apple"
                    "ticker":       chunk["ticker"],       # "AAPL"
                    "year":         chunk["year"],          # 2023
                    "source":       chunk["source"],        # "SEC EDGAR 10-K"
                    "filename":     chunk["filename"],      # "apple_2023.txt"
                    "chunk_index":  chunk["chunk_index"],   # Position within the doc
                    "total_chunks": chunk["total_chunks"],  # Total number of chunks
                }
            )
        )

    # Insert in batches of 100 (avoid timeouts on large volumes)
    BATCH_SIZE = 100
    print(f"\n Inserting {len(points)} points in batches of {BATCH_SIZE}...")

    for start in tqdm(range(0, len(points), BATCH_SIZE), desc="  Inserting"):
        batch = points[start:start + BATCH_SIZE]
        client.upsert(
            collection_name=COLLECTION_NAME,
            points=batch,
        )

    # Final check
    count = client.count(collection_name=COLLECTION_NAME).count
    print(f"\n   {count} points inserted into collection '{COLLECTION_NAME}'")

    # Test search to verify everything works
    print("\n🔍 Test search: 'revenue annual report 2023'")
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(EMBEDDING_MODEL)
    query_vector = model.encode("revenue annual report 2023").tolist()

    try:
        results = client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=3,
        ).points
    except Exception:
        # Fallback for older Qdrant client API
        results = client.search(
            collection_name=COLLECTION_NAME,
            query_vector=query_vector,
            limit=3,
        )

    print(f"  Top 3 results:")
    for i, result in enumerate(results, 1):
        text_preview = result.payload["text"][:100].replace('\n', ' ')
        print(f"  {i}. [{result.payload['company_name']} {result.payload['year']}]"
              f" score={result.score:.3f}")
        print(f"     \"{text_preview}...\"")



# MAIN — Orchestrates the full pipeline


def main():
    print(" ETL Pipeline — Phase 1")
    print("=" * 55)
    print("Steps: Extract → Transform (chunk+embed) → Load\n")

    # EXTRACT 
    print("━" * 55)
    print(" STEP 1: EXTRACT — Reading documents")
    print("━" * 55)
    documents = load_documents()

    #  TRANSFORM: Chunking 
    print("\n" + "━" * 55)
    print("  STEP 2A: TRANSFORM — Semantic chunking")
    print("━" * 55)
    chunks = chunk_documents(documents)

    # TRANSFORM: Embeddings 
    print("\n" + "━" * 55)
    print(" STEP 2B: TRANSFORM — Creating embeddings")
    print("━" * 55)
    chunks = create_embeddings(chunks)

    # LOAD 
    print("\n" + "━" * 55)
    print(" STEP 3: LOAD — Inserting into Qdrant")
    print("━" * 55)
    insert_into_qdrant(chunks)

    # FINAL SUMMARY 
    print("\n" + "=" * 55)
    print(" ETL pipeline completed successfully!")
    print(f"   {len(documents)} documents → {len(chunks)} chunks → Qdrant")
    print(f"\n   You can explore your collection at:")
    print(f"   http://localhost:6333/dashboard")


if __name__ == "__main__":
    main()