# Investigador (ADR 0048). A imagem do Python vem do role
# (observabilidade_investigador_imagem_python), com tag exata (ADR 0005), e o
# investigador usa só a biblioteca padrão.
ARG IMAGEM_PYTHON
FROM ${IMAGEM_PYTHON}

# Claude Code, binário nativo, versão e SHA-256 fixos aqui, porque o
# --checksum do ADD não lê ARG. O hash é o do linux-x64 no manifest.json da
# versão, cuja assinatura GPG (chave 31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF
# 1A7E CACE, security@anthropic.com) é conferida ao escolher a versão
# (docs/observabilidade.md, "Trocar a versão do Claude Code"). O Docker
# recusa o build se o arquivo baixado não bater.
ADD --checksum=sha256:a2df1f41bb00250992926420d0063f89b127cb81abdd284dbefb80c50ff1d026 \
    --chmod=755 \
    https://downloads.claude.ai/claude-code-releases/2.1.332/linux-x64/claude \
    /usr/local/bin/claude

# Usuário próprio, com HOME próprio e vazio: o `claude -p` roda aqui e não
# herda configuração, CLAUDE.md nem plugins de ninguém (infra#138). O
# CLAUDE_CONFIG_DIR aponta para dentro dele. /vazio é o diretório de
# trabalho da investigação. /dados nasce deste usuário para o volume
# herdar o dono.
RUN useradd --uid 10001 --create-home --home-dir /home/investigador \
        --shell /usr/sbin/nologin investigador \
    && mkdir /vazio /dados \
    && chown investigador:investigador /dados

WORKDIR /app
COPY investigador.py prompt.md mcp.json ./
COPY runbooks/ ./runbooks/

USER investigador
ENV PYTHONUNBUFFERED=1 HOME=/home/investigador \
    CLAUDE_CONFIG_DIR=/home/investigador/.claude
EXPOSE 8080
CMD ["python", "investigador.py", "servir"]
