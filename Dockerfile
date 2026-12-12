FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml README.md Makefile ./
COPY .streamlit/ .streamlit/
COPY config/ config/
COPY rules/ rules/
COPY src/ src/
COPY docs/ docs/
COPY data/.gitkeep data/.gitkeep

RUN pip install --no-cache-dir -e .

ENV LLM_MODE=none
ENV PORT=8501
EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8501\")}/_stcore/health', timeout=3)" || exit 1

CMD ["sh", "-c", "python -m dprsentinel demo --data-dir data --out-dir out --synthetic-if-empty --headless --address 0.0.0.0 --port ${PORT:-8501}"]
