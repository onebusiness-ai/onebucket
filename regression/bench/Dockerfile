# Load generator of the regression suite. Build context: the repository root.
FROM golang:1.24-alpine AS build
ENV GOTOOLCHAIN=auto
WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /out/bench ./regression/bench

FROM alpine:3.21
COPY --from=build /out/bench /usr/local/bin/bench
ENTRYPOINT ["bench"]
