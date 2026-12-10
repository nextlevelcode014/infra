terraform {
  # OpenTofu, com o state local e cifrado (ADR 0050): o arquivo
  # terraform.tfstate fica nesta pasta, fora do git, e só se lê com a
  # passphrase de ~/.config/opentofu/infra-state. O state também é o
  # inventário do Ansible (ansible/inventory/terraform.yml roda `tofu show`).
  # Perdê-lo não perde nada: os blocos de imports.tf o refazem no apply.
  encryption {
    key_provider "pbkdf2" "passphrase" {
      passphrase = trimspace(file(pathexpand("~/.config/opentofu/infra-state")))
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
