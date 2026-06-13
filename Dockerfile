
# Dockerfile — Phase 3

#
# This Dockerfile packages the ENTIRE project into a single container:
#   - Qdrant (vector database)              → internal port 6333
#   - FastAPI + LangGraph agent             → port 7860 (exposed)
#
# WHY EVERYTHING IN ONE CONTAINER?
# Hugging Face Spaces only allows a single exposed port per Space.
# So we launch Qdrant AND FastAPI together via a startup script,
# with Qdrant remaining accessible internally on localhost:6333.
#
# PORT 7860: this is the standard port expected by Hugging Face
# Spaces for Docker Spaces.

FROM python:3.11-slim

#  Environment variables 
ENV PYTHONUNBUFFERED=1 \
    QDRANT_HOST=localhost \
    QDRANT_PORT=6333 \
    QDRANT_COLLECTION=enterprise_docs

#  Install system dependencies 
# wget: to download the Qdrant binary
# curl: for health checks
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    curl \
    && rm -rf /var/lib/apt/lists/*

#  Install Qdrant (vector database) 
# We download the precompiled Qdrant binary directly
# (simpler than compiling from the Rust source)
RUN wget -q https://github.com/qdrant/qdrant/releases/download/v1.9.2/qdrant-x86_64-unknown-linux-gnu.tar.gz \
    && tar -xzf qdrant-x86_64-unknown-linux-gnu.tar.gz \
    && mv qdrant /usr/local/bin/qdrant \
    && chmod +x /usr/local/bin/qdrant \
    && rm qdrant-x86_64-unknown-linux-gnu.tar.gz

#  Working directory 
WORKDIR /app

#  Copy and install Python dependencies 
# We copy requirements.txt alone first to benefit from Docker's cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

#  Copy all project code 
COPY . .

#  Create the Qdrant storage folder 
RUN mkdir -p /app/qdrant_storage

#  Set required permissions (needed by HF Spaces) 
# HF Spaces runs containers as a non-root user
RUN chmod -R 777 /app

#  Expose the HF Spaces port 
EXPOSE 7860

#  Startup script: launches Qdrant + FastAPI 
COPY phase3_api/start.sh /app/start.sh
RUN chmod +x /app/start.sh

CMD ["/app/start.sh"]