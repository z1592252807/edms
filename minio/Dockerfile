FROM golang:1.24-bookworm AS build
WORKDIR /src
COPY source.tar.gz /tmp/source.tar.gz
COPY source.sha256 /tmp/source.sha256
RUN cd /tmp && sha256sum -c source.sha256 \
    && tar -xzf /tmp/source.tar.gz --strip-components=1 -C /src \
    && cd /src \
    && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /minio .
FROM debian:bookworm-slim
COPY --from=build /minio /usr/local/bin/minio
COPY --from=build /src/LICENSE /licenses/MINIO-LICENSE
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
EXPOSE 9000 9001
ENTRYPOINT ["/usr/local/bin/minio"]
