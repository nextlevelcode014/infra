# Faixa reservada para containers gerenciados aqui: 200-299.
# Convenção: hostname, VMID e último octeto do IP usam o mesmo número.
#   caddy        -> vmid 200 -> 10.50.0.200
#   forgejo      -> vmid 201 -> 10.50.0.201
#   vaultwarden  -> vmid 202 -> 10.50.0.202
#   pi-lab       -> vmid 203 -> 10.50.0.203  (staging do Raspberry Pi)
#   bread-of-life -> vmid 204 -> 10.50.0.204
#   observabilidade -> vmid 205 -> 10.50.0.205
#   hermes       -> vmid 206 -> 10.50.0.206
# O Ansible consome isso pelo grupo "lxc" (ver inventory.tf).

module "caddy" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 200
  hostname         = "caddy"
  ip_address       = "10.50.0.200/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 1
  memory           = 512
  disk_size        = 8
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true
}

module "forgejo" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 201
  hostname         = "forgejo"
  ip_address       = "10.50.0.201/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 2
  memory           = 2048
  disk_size        = 30
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true
}

module "vaultwarden" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 202
  hostname         = "vaultwarden"
  ip_address       = "10.50.0.202/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 1
  memory           = 512
  disk_size        = 8
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true
}

module "pi_lab" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 203
  hostname         = "pi-lab"
  ip_address       = "10.50.0.203/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 4
  memory           = 4096
  disk_size        = 32
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true

  # Faz o papel do volume LUKS do Pi (/mnt/secure), onde ficam os dados dos
  # serviços e o data-root do Docker.
  mount_points = [{ path = "/mnt/secure", size = "20G" }]
}

module "bread_of_life" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 204
  hostname         = "bread-of-life"
  ip_address       = "10.50.0.204/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 1
  memory           = 1024
  disk_size        = 8
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true
}

# Prometheus, Loki, Grafana e o ntfy dos avisos
# (docs/planos/observabilidade.md, etapa 5). O tamanho é um ponto de
# partida: o plano pede medir CPU, RAM e disco com a coleta real antes de
# fixar retenção e volumes.
module "observabilidade" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 205
  hostname         = "observabilidade"
  ip_address       = "10.50.0.205/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 2
  memory           = 2048
  disk_size        = 30
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true
}

output "caddy" {
  description = "Container Caddy IP"
  value       = module.caddy.ip_address
}

output "forgejo" {
  description = "Container Forgejo IP"
  value       = module.forgejo.ip_address
}

output "vaultwarden" {
  description = "Container Vaultwarden IP"
  value       = module.vaultwarden.ip_address
}

output "pi_lab" {
  description = "Container pi-lab IP"
  value       = module.pi_lab.ip_address
}

output "observabilidade" {
  description = "Container observabilidade IP"
  value       = module.observabilidade.ip_address
}

# Agente que executa comandos: o isolamento da rede fica no compose (ADR 0075).
module "hermes" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 206
  hostname         = "hermes"
  ip_address       = "10.50.0.206/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 2
  memory           = 4096
  disk_size        = 30
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true
}

# Servidor Matrix (ADR 0086). Só a VPS chega nele, pela tailnet. O histórico
# não é apagado: o disco só cresce. Aumentar é trocar o disk_size; diminuir
# recriaria o container.
module "matrix" {
  source           = "./modules/lxc"
  node_name        = var.node_name
  vm_id            = 207
  hostname         = "matrix"
  ip_address       = "10.50.0.207/24"
  bridge           = local.lxc_bridge
  gateway          = local.lxc_gateway
  cores            = 2
  memory           = 2048
  disk_size        = 50
  datastore_id     = "local-lvm"
  template_file_id = local.ubuntu_template
  template_type    = local.template_type
  dns_servers      = local.dns_servers
  ssh_public_key   = local.ssh_public_key
  nesting          = true
}
