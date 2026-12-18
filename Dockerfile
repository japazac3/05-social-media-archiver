FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md config.yaml ./
COPY src ./src
RUN pip install --no-cache-dir ".[images]"
ENTRYPOINT ["social-archiver"]
