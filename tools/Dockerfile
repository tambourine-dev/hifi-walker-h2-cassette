# Linux build environment for the UBIFS image (case-sensitive filesystem, mkfs.ubifs).
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv python3-dev gcc liblzo2-dev mtd-utils \
 && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /venv && /venv/bin/pip install --no-cache-dir ubi_reader==0.8.16 pyelftools==0.33
ENV PATH=/venv/bin:$PATH
