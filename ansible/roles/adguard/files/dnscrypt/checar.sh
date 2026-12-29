#!/bin/sh
# Healthcheck: uma consulta que atravessa um relay (sem cache no caminho).
# Na terceira falha seguida encerra o dnscrypt-proxy, e o Docker o sobe de
# novo: ele só sorteia outro relay ao renovar o certificado, de hora em hora,
# ou ao subir. Nos primeiros 30 s as falhas não contam: ele ainda está baixando
# as listas e os certificados. O /tmp é tmpfs, vazio a cada partida.
falhas=/tmp/falhas
inicio=/tmp/inicio
[ -e "$inicio" ] || date +%s > "$inicio"

if timeout 6 nslookup -type=a example.com 127.0.0.1 >/dev/null 2>&1; then
  rm -f "$falhas"
  exit 0
fi

[ $(($(date +%s) - $(cat "$inicio"))) -lt 30 ] && exit 1

n=$(($(cat "$falhas" 2>/dev/null || echo 0) + 1))
echo "$n" > "$falhas"
if [ "$n" -ge 3 ]; then
  rm -f "$falhas"
  kill 1
fi
exit 1
