FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for Pillow / PyMuPDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md Makefile ./
COPY .streamlit/ .streamlit/
COPY config/ config/
COPY rules/ rules/
COPY src/ src/
COPY tests/ tests/
COPY docs/ docs/
COPY data/.gitkeep data/.gitkeep

RUN pip install --no-cache-dir -e ".[dev]"

ENV LLM_MODE=none
EXPOSE 8501

CMD ["python", "-m", "dprsentinel", "demo", "--data-dir", "data", "--out-dir", "out"]
