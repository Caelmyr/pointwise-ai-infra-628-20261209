FROM gcc:12 AS native
WORKDIR /src
COPY marginmux/reduce/ marginmux/reduce/
COPY Makefile .
RUN make

FROM python:3.11-slim
WORKDIR /app
COPY marginmux/ marginmux/
COPY tools/ tools/
COPY tests/ tests/
COPY sample_data/ sample_data/
COPY --from=native /src/build/ build/
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python3", "-m", "marginmux"]
