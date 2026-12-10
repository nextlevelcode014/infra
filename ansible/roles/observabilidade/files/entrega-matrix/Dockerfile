# Entrega do relatório do investigador pelo Matrix (ADR 0047). As imagens
# vêm do role (observabilidade_entrega_matrix_imagem_go), com tag exata
# (ADR 0005); o mautrix-go e o resto ficam fixos no go.sum.
ARG IMAGEM_GO
FROM ${IMAGEM_GO} AS build

# cgo só para o SQLite do armazém de chaves (mattn/go-sqlite3, que o
# cryptohelper importa). Binário estático, com a musl do Alpine.
RUN apk add --no-cache gcc musl-dev

WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY main.go ./

# A cifra é o goolm, em Go. Na v0.33.0 o padrão ainda é a libolm, que sai
# com -tags goolm; se ela voltar às dependências (tag esquecida, versão nova
# que mude a regra), o build para aqui. O verificar.py --go repete esta
# trava antes do PR (ADR 0051): mude as duas juntas.
RUN if go list -deps -tags goolm . | grep -qx 'maunium.net/go/mautrix/crypto/libolm'; then \
        echo 'crypto/libolm nas dependências: confira a tag goolm' >&2; exit 1; \
    fi
RUN CGO_ENABLED=1 go build -tags goolm,sqlite_omit_load_extension -trimpath \
        -ldflags '-s -w -linkmode external -extldflags "-static"' \
        -o /entrega-matrix . \
    && mkdir /dados

# Só o binário, os certificados e o diretório dos dados: nada para fixar
# além da imagem do build.
FROM scratch
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
COPY --from=build /entrega-matrix /entrega-matrix
COPY --from=build --chown=65532:65532 /dados /dados
USER 65532:65532
ENV DADOS=/dados SEGREDOS=/run/segredos PORTA=8080
EXPOSE 8080
ENTRYPOINT ["/entrega-matrix"]
CMD ["servir"]
