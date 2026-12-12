terraform {
  # OpenTofu, com o state local e cifrado (ADR 0050): o arquivo
  # terraform.tfstate fica nesta pasta, fora do git, e só se lê com a
  # passphrase do terraform/state.sops.yaml (ADR 0055). O state também é o
  # inventário do Ansible (ansible/inventory/terraform.yml roda `tofu show`).
  # Perdê-lo não perde nada: os blocos de imports.tf o refazem no apply.
  encryption {
    # A passphrase vem do terraform/state.sops.yaml, decifrada pelo
    # chave-do-state.sh com a chave age da máquina (ADR 0055). Pelo bash,
    # porque o Nextcloud não guarda o bit de execução (ADR 0018).
    key_provider "external" "sops" {
      command = ["bash", "${path.module}/chave-do-state.sh"]
    }

    key_provider "pbkdf2" "passphrase" {
      chain = key_provider.external.sops
    }

    method "aes_gcm" "passphrase" {
      keys = key_provider.pbkdf2.passphrase
    }

    # enforced: sem o método, o tofu recusa gravar state ou plano em texto
    # puro, em vez de cair no padrão sem cifra.
    state {
      method   = method.aes_gcm.passphrase
      enforced = true
    }

    plan {
      method   = method.aes_gcm.passphrase
      enforced = true
    }
  }

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.114"
    }
    ansible = {
      source  = "ansible/ansible"
      version = "1.3.0"
    }
  }
}
