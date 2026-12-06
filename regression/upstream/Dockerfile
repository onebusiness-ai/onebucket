# The last open-source MinIO server release, built from its published source.
#
# The regression suite uses it for one thing: to write a deployment the way an
# existing MinIO installation would have, so the upgrade tests can start
# OneBucket on that data. Upstream no longer publishes container images, so
# the binary is compiled here by the Go toolchain from the module proxy.
# No file of this image is part of OneBucket.
FROM golang:1.24-alpine AS build
ARG UPSTREAM_REF=RELEASE.2025-10-15T17-29-55Z
ENV CGO_ENABLED=0 GOTOOLCHAIN=auto
RUN go install -trimpath -ldflags "-s -w" github.com/minio/minio@${UPSTREAM_REF}

FROM alpine:3.20
RUN apk add --no-cache ca-certificates
COPY --from=build /go/bin/minio /usr/bin/minio
ENTRYPOINT ["/usr/bin/minio"]
