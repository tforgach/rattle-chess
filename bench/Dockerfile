# Rattle's tools, from docker/Dockerfile, with what Blood and Rust need to build beside them.
FROM rattle-build
RUN apt-get update && apt-get install -y --no-install-recommends clang lld llvm python3 && rm -rf /var/lib/apt/lists/*
RUN rustup toolchain install stable --profile minimal
