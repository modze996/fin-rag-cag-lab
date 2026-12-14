FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[llm]"
COPY eval ./eval
COPY tests ./tests
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "finlab.evaluate", "--stub"]
