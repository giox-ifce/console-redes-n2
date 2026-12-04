# Arquitetura

## 1. Visão de componentes

```mermaid
flowchart LR
  NAV[Navegador] -->|HTTPS 443| AP[Apache<br/>TLS, HSTS, estáticos]
  AP -->|proxy 127.0.0.1:8001| GU[Gunicorn<br/>console-n2.service]
  GU --> DJ[Django: app servicos]
  DJ --> DB[(SQLite<br/>transaction_mode IMMEDIATE)]
  EX[executor_lab<br/>console-n2-executor.service] --> DB
  DJ -->|remoto.py: Paramiko| SSH[SSH consolessh@192.168.100.10]
  SSH -->|sudo -n| SC[Scripts fixos /usr/local/sbin<br/>console-dns, console-dhcp,<br/>console-vpn, console-servico]
  DJ -->|base.py: sudo -n local| SC
  SC --> SRV[BIND9 · Kea · WireGuard/nftables ·<br/>Apache · vsftpd · Postfix · Dovecot · OpenSSH]
  EX -->|agente.py: HTTP + HMAC| AG[Agente Windows :8765]
  AG -->|VBoxManage| VB[VirtualBox: clones vinculados]
```

| Componente | Responsabilidade | Arquivos |
|---|---|---|
| Camada web | Views, formulários, confirmação, mensagens, polling JSON | `servicos/views_*.py`, `servicos/templates/` |
| Segurança | Login limitado, sessão, perfis, escopo por servidor | `servicos/seguranca.py`, `servicos/permissoes.py` |
| Domínio | Validação, versões, tarefas, regras (cota, capacidade, faixas) | `servicos/dns.py`, `dhcp.py`, `lab.py`, `vpn.py`, `base.py` |
| Auditoria | Registro imutável e sanitizado | `servicos/auditoria.py`, `AuditoriaEvento` |
| Canais de execução | SSH com host verificado; canal local por `sudo` restrito; agente HTTP com HMAC | `servicos/remoto.py`, `servicos/base.py`, `servicos/agente.py` |
| Scripts privilegiados | Únicos pontos com root: validam argumentos de novo, fazem backup, aplicam, confirmam e revertem | `infra/scripts/console-*` |
| Executor | Processa tarefas assíncronas do laboratório e reconcilia | `management/commands/executor_lab.py` |

## 2. Padrão de alteração (todas as escritas)

```mermaid
sequenceDiagram
  participant U as Usuário
  participant C as Console (Django)
  participant S as Script root
  participant R as Serviço
  U->>C: POST (CSRF + chave de idempotência)
  C->>C: permissão + escopo + validação
  C->>C: Tarefa / versão "em execução" (lock por recurso)
  C->>S: sudo -n script args (via SSH ou canal local)
  S->>S: valida argumentos (2ª barreira) e copia a configuração anterior
  S->>R: grava, valida com a ferramenta do serviço, recarrega
  S->>R: confirma (estado, porta, valor efetivo)
  alt falhou
    S->>R: restaura anterior e recarrega
    S-->>C: rc≠0 (recusado/falha, rollback feito)
  else ok
    S-->>C: rc=0 OK
  end
  C->>C: conclui Tarefa/versão + AuditoriaEvento
  C-->>U: "Concluído e verificado" ou motivo da falha
  Note over C,S: tempo esgotado ⇒ estado "desconhecido" + reconciliação, nunca sucesso presumido
```

## 3. Implantação

| Unidade | Tipo | Detalhe |
|---|---|---|
| `apache2` | systemd | vhost `infra/config/apache-console-n2.conf`: TLS (`/etc/console-n2/tls/console.{crt,key}`), HSTS, `Alias /static/ → /var/www/console-n2/static`, `ProxyPass / http://127.0.0.1:8001/` |
| `console-n2.service` | systemd | Gunicorn no venv `~/venv`, usuário `giovanni`, `EnvironmentFile=/etc/console-n2/console.env` |
| `console-n2-executor.service` | systemd | `manage.py executor_lab` em laço |
| `vpn-redes.service`, `vpn-sede-web.service` | systemd | Namespaces e túnel WireGuard do incremento |
| Drop-in `kea-dhcp4-server-espera-enp0s8.conf` | systemd | Kea só inicia com a enp0s8 pronta |
| Scripts | `/usr/local/sbin/console-*` | root:root 755 |
| Regras sudo | `/etc/sudoers.d/console-*` | 440, validadas com `visudo -cf` |

## 4. Decisões

Registradas em [adr/](adr/): ADR-001 a ADR-004 (decisões dos módulos) e [ADR-005](adr/ADR-005-canal-local-ssh.md) (controle do SSH por canal local).
