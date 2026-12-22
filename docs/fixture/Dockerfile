FROM python:3.11-slim
ARG REPOSITORY
ARG REVISION
LABEL org.opencontainers.image.source="$REPOSITORY" \
      org.opencontainers.image.revision="$REVISION" \
      org.embodied-fc.arena.pilot-protocol="1"
COPY pilot.py /pilot.py
USER 65534:65534
ENTRYPOINT ["python", "-u", "/pilot.py"]
