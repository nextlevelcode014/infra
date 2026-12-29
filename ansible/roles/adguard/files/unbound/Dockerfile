# Unbound recursivo, a reserva do DNS (ADR 0076). O pacote é o do Debian, que
# traz as correções de segurança: subir a data da imagem base refaz o build e
# instala o pacote atual.
ARG IMAGEM_BASE
FROM ${IMAGEM_BASE}
# dns-root-data traz a âncora do DNSSEC.
RUN apt-get update \
    && apt-get install -y --no-install-recommends unbound dns-root-data \
    && rm -rf /var/lib/apt/lists/*
USER unbound
CMD ["unbound", "-d", "-p", "-c", "/etc/unbound/unbound.conf"]
