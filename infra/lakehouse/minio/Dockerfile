# syntax=docker/dockerfile:1
FROM alpine:3.23@sha256:469c9ea410b9215eaee7976ba6c0639039b444be8e5d638f7abbada189971eb2 AS base

FROM base AS client
ADD --checksum=sha256:ac90da87a35641be5a0ac75d49de5161ddb47d629b5ba01261b0ae9e00aea15f --chmod=0755 \
    https://github.com/minio/mc/releases/download/RELEASE.2025-04-16T18-13-26Z/mc.linux-amd64.RELEASE.2025-04-16T18-13-26Z /usr/local/bin/mc
ENTRYPOINT ["mc"]

FROM base AS server
RUN apk add --no-cache curl
ADD --checksum=sha256:53e2a2cb16c5366ea6fbbc479c19ddb4c6a0948273e752f740fb1fbf27bb817c --chmod=0755 \
    https://github.com/minio/minio/releases/download/RELEASE.2025-04-22T22-12-26Z/minio.linux-amd64.RELEASE.2025-04-22T22-12-26Z /usr/local/bin/minio
ENTRYPOINT ["minio"]
