# OneBucket container image.
#
# Builds the `onebucket` binary from this source tree and runs it. Nothing is
# downloaded from upstream MinIO release servers: the only network access
# during the build is the Go toolchain fetching third-party Go modules.
#
#   docker build -t onebucket:dev .                  # server image (also contains mc)
#   docker build --target mc -t onebucket-mc:dev .   # client-only image
#   docker run -p 9000:9000 -p 9001:9001 -v onebucket-data:/data \
#       -e ONEBUCKET_ROOT_USER=... -e ONEBUCKET_ROOT_PASSWORD=... \
#       onebucket:dev server /data --console-address ":9001"
#
# `make docker` runs the same build and additionally stamps version
# information into the binary (see the LDFLAGS build argument).

# The build stage always runs on the machine doing the build and cross-compiles
# for the requested platform, so multi-architecture builds need no emulation.
FROM --platform=$BUILDPLATFORM golang:1.24-alpine AS build

ARG TARGETOS
ARG TARGETARCH

# Linker flags. `make docker` passes the output of buildscripts/gen-ldflags.go
# so the binary reports the commit it was built from. A plain `docker build .`
# cannot compute these (.git is excluded by .dockerignore) and produces a
# binary that reports a DEVELOPMENT version.
ARG LDFLAGS="-s -w"

ENV CGO_ENABLED=0

RUN apk add -U --no-cache ca-certificates

WORKDIR /src
COPY . .

RUN GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -tags kqueue -trimpath --ldflags "${LDFLAGS}" -o /out/onebucket .

# The mc client, built from the copy vendored under modules/mc. It is used by
# container health checks and by the Helm chart's provisioning jobs.
RUN GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -trimpath --ldflags "-s -w" -o /out/mc github.com/minio/mc

# Client-only image: docker build --target mc -t onebusinessai/mc .
FROM registry.access.redhat.com/ubi9/ubi-micro:latest AS mc

LABEL org.opencontainers.image.title="mc (built by OneBucket)" \
      org.opencontainers.image.vendor="OneBusiness" \
      org.opencontainers.image.source="https://github.com/onebusiness-ai/onebucket" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later" \
      org.opencontainers.image.description="The mc client built from the OneBucket source tree. mc is the MinIO Client; OneBucket is not affiliated with, endorsed by, or sponsored by MinIO, Inc."

COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
COPY --from=build /out/mc /usr/bin/mc
COPY modules/mc/LICENSE /licenses/LICENSE
COPY modules/mc/CREDITS /licenses/CREDITS
COPY modules/mc/NOTICE /licenses/NOTICE

ENTRYPOINT ["mc"]

FROM registry.access.redhat.com/ubi9/ubi-micro:latest

ARG VERSION="dev"

# TODO(onebucket): add org.opencontainers.image.documentation (docs site URL) once it exists.
LABEL org.opencontainers.image.title="OneBucket" \
      org.opencontainers.image.vendor="OneBusiness" \
      org.opencontainers.image.url="https://onebusiness.ai" \
      org.opencontainers.image.source="https://github.com/onebusiness-ai/onebucket" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later" \
      org.opencontainers.image.description="OneBucket is an S3-compatible object storage server. It is a community fork of the open-source MinIO server and is not affiliated with, endorsed by, or sponsored by MinIO, Inc."

# These defaults deliberately use the legacy MINIO_* names. The server copies
# a MINIO_* variable to its ONEBUCKET_* name only when the new name is unset,
# so a default given under the legacy name can be overridden with either
# -e ONEBUCKET_..._FILE or -e MINIO_..._FILE. A default given under the new
# name would silently win over a legacy override.
# The *_FILE variables name Docker secret files, as they did upstream.
ENV MINIO_ACCESS_KEY_FILE=access_key \
    MINIO_SECRET_KEY_FILE=secret_key \
    MINIO_ROOT_USER_FILE=access_key \
    MINIO_ROOT_PASSWORD_FILE=secret_key \
    MINIO_KMS_SECRET_KEY_FILE=kms_master_key \
    MINIO_CONFIG_ENV_FILE=config.env

COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
COPY --from=build /out/onebucket /usr/bin/onebucket
COPY --from=build /out/mc /usr/bin/mc

COPY CREDITS /licenses/CREDITS
COPY LICENSE /licenses/LICENSE
COPY NOTICE /licenses/NOTICE
COPY dockerscripts/docker-entrypoint.sh /usr/bin/docker-entrypoint.sh

EXPOSE 9000
VOLUME ["/data"]

ENTRYPOINT ["/usr/bin/docker-entrypoint.sh"]
CMD ["onebucket"]
