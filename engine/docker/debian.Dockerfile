# Build context: the engine/ directory, e.g. docker build -f docker/debian.Dockerfile .
FROM debian:bookworm-slim AS build
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    build-essential cmake clang libclang-dev llvm-dev pkg-config python3 git curl perl ca-certificates \
    libssl-dev zlib1g-dev libffi-dev fontconfig fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY . .
RUN ./scripts/rust-toolchain.sh
ENV PATH="/root/.cargo/bin:${PATH}" CARGO_INCREMENTAL=0 CARGO_BUILD_JOBS=2 NEXUS_ALLOW_NON_ALPINE=1
RUN ./scripts/bootstrap-engine.sh && ./scripts/build-engine.sh
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libgcc-s1 libstdc++6 fontconfig fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* && useradd --system --create-home nexus
COPY --from=build /src/vendor/obscura/target/release/obscura /usr/local/bin/obscura
COPY --from=build /src/vendor/obscura/target/release/obscura-worker /usr/local/bin/obscura-worker
COPY scripts/nexus.sh /usr/local/bin/nexus
ENV HOME=/home/nexus NEXUS_ENGINE_BIN=/usr/local/bin/obscura
USER nexus
EXPOSE 9222
ENTRYPOINT ["nexus"]
CMD ["serve"]
