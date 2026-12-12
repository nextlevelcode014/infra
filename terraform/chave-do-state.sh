#!/usr/bin/env bash
# Entrega ao OpenTofu a passphrase do state, decifrada do SOPS (ADR 0055),
# pelo protocolo do key_provider "external". As duas stacks chamam este
# script nos versions.tf, e o pbkdf2 recebe a frase pelo chain: deriva a
# mesma chave que o antigo passphrase = file(...), então o state de antes
# abre sem ser cifrado de novo.
#
# Sai sempre com as duas chaves. O OpenTofu só manda metadado do external
# quando ele mesmo gravou, e o state cifrado pelo passphrase direto não tem:
# a entrada chega null, e sem a decryption_key o pbkdf2 não decifra.
#
# A frase só vai para o stdout do OpenTofu, em base64. Erro do sops (sem a
# chave age, arquivo ausente) sai no stderr e o tofu para em "Unable to
# fetch encryption key data".
set -euo pipefail

arquivo="$(dirname "$(readlink -f "$0")")/state.sops.yaml"

echo '{"magic":"OpenTofu-External-Key-Provider","version":1}'
cat > /dev/null

frase=$(sops --decrypt --extract '["passphrase"]' "$arquivo")
if [ "${#frase}" -lt 16 ]; then
  echo "A passphrase em $arquivo tem menos de 16 caracteres." >&2
  exit 1
fi
chave=$(printf '%s' "$frase" | base64 -w0)
unset frase
printf '{"keys":{"encryption_key":"%s","decryption_key":"%s"},"meta":{"external_data":{}}}\n' "$chave" "$chave"
