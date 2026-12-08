FROM debian@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e
RUN dpkg --add-architecture arm64 && apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      ca-certificates cmake ninja-build make gcc g++ gcc-arm-none-eabi \
      libnewlib-arm-none-eabi gcc-aarch64-linux-gnu g++-aarch64-linux-gnu \
      libusb-1.0-0-dev:arm64 pkg-config python3 git && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /work
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      libstdc++-arm-none-eabi-dev libstdc++-arm-none-eabi-newlib && \
    rm -rf /var/lib/apt/lists/*
