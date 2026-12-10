FROM python:3.12-slim

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt \
    && useradd --uid 1003 --user-group --no-create-home --shell /usr/sbin/nologin syndic \
    && mkdir -p /opt/app/state

COPY --from=ghcr.io/spiffe/spire-agent:1.15.3 /opt/spire/bin/spire-agent /usr/local/bin/spire-agent

WORKDIR /opt/app
ENV PYTHONPATH=/opt/app
COPY gateway /opt/app/gateway
COPY rules /opt/app/rules
COPY connectors /opt/app/connectors
COPY model /opt/app/model
COPY policy /opt/app/policy
COPY web /opt/app/web
COPY corpus /opt/app/corpus
RUN chown -R syndic:syndic /opt/app

USER syndic
EXPOSE 9090
ENTRYPOINT ["python3", "-u", "-m", "gateway"]
CMD ["gateway"]
HEALTHCHECK --interval=10s --timeout=3s --retries=10 \
    CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9090/health', timeout=2)"]

LABEL org.opencontainers.image.title="syndic" \
      org.opencontainers.image.description="Gateway that answers a finance question for a person and keeps the decision." \
      org.opencontainers.image.version="1.3" \
      org.opencontainers.image.vendor="Marifort" \
      org.opencontainers.image.authors="Marifort" \
      com.marifort.copyright="Copyright 2026 Marifort"
