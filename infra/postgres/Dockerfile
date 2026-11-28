FROM golang:1.27.4-bookworm AS gosu-build
WORKDIR /src
RUN git init \
    && git remote add origin https://github.com/tianon/gosu.git \
    && git fetch --depth 1 origin 29b939aa5bd4dc588af765b8248f6e39150d2565 \
    && git checkout --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "29b939aa5bd4dc588af765b8248f6e39150d2565" \
    && CGO_ENABLED=0 go build -mod=readonly -trimpath -ldflags="-s -w" -o /gosu .

FROM postgres:18.7-bookworm
RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*
COPY --from=gosu-build /gosu /usr/local/bin/gosu
COPY backend/init-local-db.sh /docker-entrypoint-initdb.d/01-roles.sh
RUN chmod 0555 /docker-entrypoint-initdb.d/01-roles.sh
USER postgres
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 CMD pg_isready -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" || exit 1
