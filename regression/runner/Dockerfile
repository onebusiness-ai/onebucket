# Test runner: Python, pytest, the AWS SDK, and the mc client taken from the
# OneBucket image under test.
ARG ONEBUCKET_IMAGE=onebucket-regression:local
FROM ${ONEBUCKET_IMAGE} AS onebucket

FROM python:3.12-slim
COPY --from=onebucket /usr/bin/mc /usr/local/bin/mc
COPY runner/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MC_CONFIG_DIR=/tmp/mc
WORKDIR /suite/tests
