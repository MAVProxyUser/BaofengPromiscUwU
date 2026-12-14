FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake git pkg-config libsndfile1-dev libpulse-dev \
    libncurses-dev libcodec2-dev ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=mbelib / /src/mbelib/
RUN cmake -S /src/mbelib -B /build/mbe -DCMAKE_BUILD_TYPE=Release \
    && cmake --build /build/mbe -j4 && cmake --install /build/mbe && ldconfig
COPY . /src/dsd-fme/
RUN cmake -S /src/dsd-fme -B /build/dsd -DCMAKE_BUILD_TYPE=Release \
    -DCOLORS=OFF -DCOLORSLOGS=OFF \
    && cmake --build /build/dsd -j4
ENTRYPOINT ["/build/dsd/dsd-fme"]
