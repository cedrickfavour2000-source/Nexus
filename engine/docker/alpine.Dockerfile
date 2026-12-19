# Build context: the engine/ directory, e.g. docker build -f docker/alpine.Dockerfile .
# Native Alpine/musl build. This is a source build, not a glibc binary copied in.
FROM alpine:3.23 AS build
RUN apk add --no-cache bash build-base cmake clang llvm llvm-dev libclang libclang-dev \
    python3 pkgconf musl-dev linux-headers curl git perl ca-certificates openssl-dev \
    zlib-dev libffi-dev file pax-utils fontconfig ttf-dejavu
WORKDIR /src
COPY . .
RUN ./scripts/rust-toolchain.sh
ENV PATH="/root/.cargo/bin:${PATH}" CARGO_INCREMENTAL=0 CARGO_BUILD_JOBS=2
RUN ./scripts/bootstrap-engine.sh
RUN ./scripts/build-engine.sh

FROM alpine:3.23 AS runtime
RUN apk add --no-cache ca-certificates libgcc libstdc++ fontconfig ttf-dejavu
RUN addgroup -S nexus && adduser -S -G nexus nexus
WORKDIR /opt/nexus
COPY --from=build /src/vendor/obscura/target/release/obscura /usr/local/bin/obscura
COPY --from=build /src/vendor/obscura/target/release/obscura-worker /usr/local/bin/obscura-worker
COPY scripts/nexus.sh /usr/local/bin/nexus
RUN chmod 0755 /usr/local/bin/nexus /usr/local/bin/obscura /usr/local/bin/obscura-worker \
    && mkdir -p /home/nexus/.config/nexus /home/nexus/.local/share/nexus \
    && chown -R nexus:nexus /home/nexus
USER nexus
ENV HOME=/home/nexus NEXUS_ENGINE_BIN=/usr/local/bin/obscura
EXPOSE 9222
ENTRYPOINT ["nexus"]
CMD ["serve"]
