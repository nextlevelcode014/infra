# Saída do investigador para a API da Anthropic (ADR 0048): Smokescreen, um
# proxy CONNECT que só deixa passar os domínios do ACL e recusa endereço
# privado, de loopback e da faixa da tailnet.
#
# Versão e SHA-256 aqui porque o --checksum do ADD não lê ARG. O hash é o do
# SHA256SUMS do release (sem assinatura: ver o ADR); o Docker recusa o build
# se o arquivo baixado não bater. Trocar a versão: docs/observabilidade.md.
ARG IMAGEM_BASE
FROM ${IMAGEM_BASE} AS baixar
ADD --checksum=sha256:6021eda5f2c95e37c7fc1966debccf3714f8740e2784ed9e9d0087b21a0ccf06 \
    https://github.com/stripe/smokescreen/releases/download/v1.0.1/smokescreen_v1.0.1_linux_amd64.tar.gz \
    /tmp/smokescreen.tar.gz
# O tarball traz o binário num diretório com o nome do release. Sem
# --strip-components, que o tar do busybox pode não ter.
RUN tar -xzf /tmp/smokescreen.tar.gz -C /tmp \
    && install -m 0555 /tmp/smokescreen_v1.0.1_linux_amd64/smokescreen /smokescreen

# Binário estático: nada além dele. Sem certificados, porque o CONNECT só
# repassa o TLS de quem chama, ponta a ponta.
FROM scratch
COPY --from=baixar /smokescreen /smokescreen
USER 65532:65532
EXPOSE 4750
ENTRYPOINT ["/smokescreen"]
CMD ["--config-file", "/etc/smokescreen/config.yml"]
