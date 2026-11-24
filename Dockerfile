# Headless always-on option: discovery, scoring, CV prep, dry-run/auto applications, monitoring, reports.
# Assisted applications need a visible browser -> run those natively, not in Docker.
FROM mcr.microsoft.com/playwright/python:v1.49.0-noble
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir -e .
COPY config ./config
COPY profile ./profile
ENV TZ=America/Sao_Paulo GMJ_HOME=/app
CMD ["gmj", "daemon"]
