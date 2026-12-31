FROM python:3.12-slim
RUN useradd -m -u 1000 app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV HOST=0.0.0.0 PORT=7860 TRUST_PROXY=1 DATA_DIR=/tmp/spelling-tax \
    TIKTOKEN_CACHE_DIR=/app/.cache/tiktoken HF_HOME=/app/.cache/hf
COPY --chown=app . .
RUN chown -R app /app
USER app
# fetch tokenizer files at build time; a failure only hides that tokenizer
RUN python -c "import tokens; print(list(tokens.counters()))" || true
EXPOSE 7860
CMD ["python", "app.py"]
