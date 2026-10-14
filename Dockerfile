FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY ncap_p0 ./ncap_p0
RUN pip install --no-cache-dir . && mkdir -p /data
ENV NCAP_DB_PATH=/data/governance.db NCAP_OPERATIONAL_HOST=0.0.0.0 NCAP_OPERATIONAL_PORT=9108
EXPOSE 9108
VOLUME ["/data"]
CMD ["python", "-m", "ncap_p0.organization.operational_main"]
