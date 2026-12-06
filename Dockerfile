FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.13-slim
WORKDIR /app
RUN useradd --system --create-home app && mkdir /data && chown app:app /data
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" TWBANK_DB=/data/twbank.sqlite3
USER app
EXPOSE 3010
CMD ["uvicorn", "sure_twbank.app:app", "--host", "0.0.0.0", "--port", "3010"]
