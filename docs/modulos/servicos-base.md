# Módulo: serviços da base (itens 5.1 a 5.3 e seção 6)

## 1. Objetivo
Operar os serviços já existentes no nobo — Apache (site e console), FTP (vsftpd), SMTP (Postfix), IMAP (Dovecot) e SSH (OpenSSH) — sem acesso de root manual, com verificação do resultado, configurações validadas e versionadas, e sem perder o controle do servidor ao mexer no próprio SSH.

## 2. Funcionalidades
| Item | Funcionalidade | Perfil |
|---|---|---|
| 5.1 | Estado de cada serviço (ativo/inativo/falha/desconhecido, desde quando, saúde da porta, canal), atualizado a cada 5 s | leitor |
| 5.1 | Iniciar, parar e reiniciar com confirmação e **verificação posterior** (estado + porta) | operador `nobo` |
| 5.2 | Uma configuração validada por serviço, com cópia da anterior, validação pela ferramenta, recarga, confirmação, versões e restauração | administrador |
| 5.3 | Resumo da fila do Postfix e logs (journal) por serviço com filtro e paginação | leitor |
| 6 | Controle do SSH por **canal local** independente + religamento automático armado | operador `nobo` |

## 3. Configurações gerenciadas
| Parâmetro | Serviço | Arquivo | Faixa | Validação | Recarga |
|---|---|---|---|---|---|
| `vsftpd_max_clients` | vsftpd | `/etc/vsftpd.conf` (`max_clients=`) | 1–200 | modo `listen` presente | `systemctl restart vsftpd` |
| `postfix_message_size_limit` | Postfix | `main.cf` via `postconf -e` | 1 MiB–50 MiB | `postfix check` | `systemctl reload postfix` |
| `dovecot_imap_conexoes` | Dovecot | `/etc/dovecot/conf.d/99-console.conf` (`mail_max_userip_connections` em `protocol imap`) | 1–50 | `doveconf -n` | `systemctl reload dovecot` |
| `ssh_max_auth_tries` | OpenSSH | `/etc/ssh/sshd_config.d/00-console.conf` (`MaxAuthTries`) | 1–10 | `sshd -t` | `systemctl reload ssh` + **nova conexão SSH confirmada** |

Fluxo no script `console-servico cfg-aplicar`: faixa (2ª barreira) → cópia em `/var/lib/console-servico/backup/<param>.anterior` → escrita → validação (falhou: restaura, código 3) → recarga → confirmação de **estado ativo + porta respondendo + valor efetivo lido do serviço** (falhou: restaura e recarrega, código 4).

O console registra cada tentativa em `ConfigVersao` (anterior → novo, situação, motivo, origem, usuário) e oferece **Restaurar** para versões aplicadas.

## 4. Regras de segurança operacional
- **Apache não pode ser parado pelo painel** (o console é publicado por ele); "Reiniciar" usa `apachectl -k graceful`, que não derruba conexões em curso. Contingência: console da VM.
- Uma operação por serviço por vez (lock por `recurso=base:<unidade>` por 120 s).
- Idempotência: cada formulário carrega `idem`; reenvio não repete a ação.
- Tempo esgotado ⇒ tarefa `desconhecido` e orientação para consultar o estado antes de repetir.

## 5. Controle do SSH sem depender do SSH (seção 6) — ADR-005
O console normalmente fala com o servidor **por SSH**. Parar ou reconfigurar o SSH por esse mesmo canal faria o painel perder o controle. Solução:

1. **Canal local:** toda operação sobre o `ssh` (e o parâmetro `ssh_max_auth_tries`) é executada pelo próprio processo do console com `sudo -n /usr/local/sbin/console-servico …`, autorizado por uma regra sudo **restrita a esse único script** para o usuário `giovanni`. Não depende do sshd.
2. **Religamento armado:** ao parar o SSH, o script cria um timer transitório `systemd-run --unit=console-ssh-religa --on-active=180` que executa `systemctl start ssh` em 180 s. Qualquer nova ação sobre o SSH desarma o timer.
3. **Verificação:** após alterar `MaxAuthTries`, o console abre uma **nova** conexão SSH e só então registra "nova conexão SSH confirmada".
4. **Fallback:** se o SSH estiver indisponível para os demais serviços, o adaptador usa o canal local e indica `local (SSH indisponível)`.

**Recuperação pelo painel (demonstrada em `evidencias/T-BASE.txt`):** Parar SSH → canal SSH indisponível (`ErroConexao`) → estado lido pelo canal local mostra `inativo` e "religamento automático armado" → Iniciar → `active / saúde ok` → canal SSH restabelecido.

## 6. Arquivos
`infra/scripts/console-servico`, `infra/sudoers/console-servico`, `servicos/base.py`, `servicos/views_base.py`, `servicos/templates/servicos/base_servicos.html`, `servicos/tests_base.py`, migração `0007_configversao`.

## 7. Testes e evidências
- Automatizados: `servicos/tests_base.py` (ciclo de vida verificado e idempotente, Apache stop recusado, configuração fora da faixa recusada, versão com anterior, confirmação da nova conexão SSH, 403 para operador em configuração e para leitor em ação).
- Real: `evidencias/T-BASE.txt` — 4 configurações aplicadas, valor inválido recusado no console e no script (código 3), ciclo de vida de vsftpd/dovecot/postfix/apache2 verificado, SSH parado e religado pelo canal local, e **T-BASE** (HTTP 200, FTP com SHA-256 igual, SMTP aceito, IMAP entregue, SSH por chave com host verificado).
