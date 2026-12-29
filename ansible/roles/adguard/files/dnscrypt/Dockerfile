# dnscrypt-proxy (ADR 0076). Não há imagem oficial: o binário é o do release.
#
# Versão e SHA-256 aqui porque o --checksum do ADD não lê ARG. Os hashes são
# dos tarballs conferidos com a chave minisign do projeto. Trocar a versão:
# docs/adguard.md, "Atualizar".
ARG IMAGEM_BASE
FROM ${IMAGEM_BASE} AS baixar-arm64
ADD --checksum=sha256:771b7dfe2c3123866428a1ff0a72d927459c60f1512baeb224d8662c9df3bead \
    https://github.com/DNSCrypt/dnscrypt-proxy/releases/download/2.1.22/dnscrypt-proxy-linux_arm64-2.1.22.tar.gz \
    /tmp/dnscrypt-proxy.tar.gz

FROM ${IMAGEM_BASE} AS baixar-amd64
ADD --checksum=sha256:240242ade9fcaf4370f4fc4f8da4596bbd7ce07f88e586722aa01d2c627c6e96 \
    https://github.com/DNSCrypt/dnscrypt-proxy/releases/download/2.1.22/dnscrypt-proxy-linux_x86_64-2.1.22.tar.gz \
    /tmp/dnscrypt-proxy.tar.gz

FROM baixar-${TARGETARCH} AS extrair
RUN mkdir /tmp/x && tar -xzf /tmp/dnscrypt-proxy.tar.gz -C /tmp/x \
    && install -m 0555 /tmp/x/*/dnscrypt-proxy /dnscrypt-proxy

FROM ${IMAGEM_BASE}
COPY --from=extrair /dnscrypt-proxy /usr/local/bin/dnscrypt-proxy
COPY --chmod=0555 checar.sh /usr/local/bin/checar
# O volume nasce com o dono do diretório da imagem.
RUN mkdir /cache && chown nobody /cache
USER nobody
CMD ["dnscrypt-proxy", "-config", "/etc/dnscrypt-proxy.toml"]
