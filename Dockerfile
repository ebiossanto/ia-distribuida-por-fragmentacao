FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY ncap_p0 ./ncap_p0
RUN pip install --no-cache-dir . && mkdir -p /data

# Dentro de um container é preciso bindar em 0.0.0.0 para a porta ser
# alcançável de fora. Isso é um opt-in deliberado do artefato: sem
# NCAP_OPERATIONAL_EXPOSE o processo se recusa a sair do loopback, e
# NCAP_DB_PATH é obrigatório (nenhum banco é criado implicitamente).
ENV NCAP_DB_PATH=/data/governance.db \
    NCAP_OPERATIONAL_HOST=0.0.0.0 \
    NCAP_OPERATIONAL_EXPOSE=yes \
    NCAP_OPERATIONAL_PORT=9108

EXPOSE 9108
VOLUME ["/data"]
CMD ["python", "-m", "ncap_p0.organization.operational_main"]
