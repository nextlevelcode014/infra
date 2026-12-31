# Cada objeto real do Proxmox entra no state por import (ADR 0050). Os blocos
# ficam de propósito: com o state perdido ou numa máquina sem ele, o
# `tofu apply` refaz o state a partir do Proxmox, sem criar nada. Com o
# objeto já no state, o bloco não faz nada.
#
# O ID do bpg/proxmox é <nó>/<VMID>. Os ansible_host não têm objeto real: o
# apply os cria.
#
# Container ou VM novo ganha o seu bloco aqui **depois** do apply que o cria
# (AGENTS.md, "Como adicionar um container"): import de um objeto que ainda
# não existe falha o plano. Pelo mesmo motivo, objeto que deixou de existir
# tem o bloco tirado junto com o recurso.

import {
  to = module.caddy.proxmox_virtual_environment_container.this
  id = "${var.node_name}/200"
}

import {
  to = module.forgejo.proxmox_virtual_environment_container.this
  id = "${var.node_name}/201"
}

import {
  to = module.vaultwarden.proxmox_virtual_environment_container.this
  id = "${var.node_name}/202"
}

import {
  to = module.pi_lab.proxmox_virtual_environment_container.this
  id = "${var.node_name}/203"
}

import {
  to = module.bread_of_life.proxmox_virtual_environment_container.this
  id = "${var.node_name}/204"
}

import {
  to = module.observabilidade.proxmox_virtual_environment_container.this
  id = "${var.node_name}/205"
}

import {
  to = module.hermes.proxmox_virtual_environment_container.this
  id = "${var.node_name}/206"
}

import {
  to = module.matrix.proxmox_virtual_environment_container.this
  id = "${var.node_name}/207"
}

import {
  to = proxmox_virtual_environment_vm.forgejo_runner
  id = "${var.node_name}/${local.runner_rede.runner_vmid}"
}
