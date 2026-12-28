# QEMU with a plugin that counts instructions. It runs x86-64 programs without Rosetta.
# Built from source, since Debian's and Fedora's packages leave plugins out.
FROM --platform=linux/amd64 debian:trixie-slim AS x86
RUN mkdir -p /x86/lib /x86/lib64 && cp -r /lib/x86_64-linux-gnu /x86/lib/ && cp -L /lib64/ld-linux-x86-64.so.2 /x86/lib64/

FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gcc libc6-dev libglib2.0-dev \
    make ninja-build pkg-config python3 python3-venv xz-utils flex bison && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://download.qemu.org/qemu-10.0.3.tar.xz | tar -xJ -C /opt && cd /opt/qemu-10.0.3 && \
    ./configure --target-list=x86_64-linux-user --enable-plugins --disable-system --disable-tools --disable-docs --disable-werror && \
    ninja -C build qemu-x86_64 && cp build/qemu-x86_64 /usr/local/bin/ && cp include/qemu/qemu-plugin.h /usr/include/ && rm -rf /opt/qemu-10.0.3
# The libc of the programs that link to it
COPY --from=x86 /x86 /x86
COPY insns.c /
RUN gcc -shared -fPIC -O2 $(pkg-config --cflags glib-2.0) -o /insns.so /insns.c
