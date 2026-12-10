# Cada objeto real da Hetzner entra no state por import (ADR 0050). Os blocos
# ficam de propósito: com o state perdido ou numa máquina sem ele, o
# `tofu apply` refaz o state a partir da API, sem criar nada. Com o objeto
# já no state, o bloco não faz nada.

# A VPS foi criada à mão no console; a configuração em server.tf foi gerada
# a partir dela (plan -generate-config-out). VPS nova é outro ID: troque aqui
# (o data source abaixo usa o mesmo), ou todo plano falha.
locals {
  vps_id = 167186432
}

import {
  to = hcloud_server.vps
  id = tostring(local.vps_id)
}

import {
  to = hcloud_firewall.vps
  id = "11773186"
}

# O attachment usa o ID do firewall.
import {
  to = hcloud_firewall_attachment.vps
  id = "11773186"
}

# O PTR só existe com o piloto ligado. O ID é s-<servidor>-<IPv4>; o IP vem
# da API pelo data source, para não ficar escrito no repo.
data "hcloud_server" "vps" {
  id = local.vps_id
}

import {
  for_each = var.mailserver_piloto_habilitado ? { piloto = 0 } : {}
  to       = hcloud_rdns.mailserver[each.value]
  id       = "s-${data.hcloud_server.vps.id}-${data.hcloud_server.vps.ipv4_address}"
}
