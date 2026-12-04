# Módulo: segurança, sessões e auditoria

## 1. Objetivo
Garantir que só pessoas autorizadas operem o console, no escopo certo, por canal cifrado, e que tudo fique registrado de forma não alterável.

## 2. Autenticação
- Login do Django com view própria `LoginLimitado` (`/accounts/login/`).
- **Limite de tentativas:** 5 falhas em 15 minutos para o mesmo usuário ⇒ resposta **HTTP 429** e tela "bloqueado temporariamente". A contagem é feita por `seguranca.falhas_recentes` sobre as falhas registradas na janela de 15 minutos.
- Sinais `user_login_failed`, `user_logged_in`, `user_logged_out` registram `login` com sucesso/falha/saída.

## 3. Sessões
| Regra | Valor | Onde |
|---|---|---|
| Inatividade | 15 min (polling `/api/` não conta como atividade) | `SessaoMiddleware` |
| Duração absoluta | 8 h desde o login | `SessaoMiddleware` (marca `inicio` na sessão) |
| Cookies | `Secure`, `HttpOnly`, `SameSite=Lax` | `settings.py` (bloco HTTPS) |
| CSRF | obrigatório em todo POST; origem confiável `https://console.empresa.test` | `CSRF_TRUSTED_ORIGINS` |

Ao expirar, a sessão é encerrada e o usuário volta ao login.

## 4. Autorização
Perfis por grupo e escopo por servidor — ver [../permissoes.md](../permissoes.md).

## 5. HTTPS
- Apache termina TLS com certificado **autoassinado** do laboratório (`/etc/console-n2/tls/console.crt` e `.key`, chave 600 root) para `console.empresa.test`.
- HSTS (`Strict-Transport-Security`) ativo; Django confia em `X-Forwarded-Proto` (`SECURE_PROXY_SSL_HEADER`) apenas quando `CONSOLE_HTTPS=1`.
- Gunicorn escuta somente em `127.0.0.1:8001`: não é alcançável pela rede.
- `DEBUG=False`, `ALLOWED_HOSTS` restrito; estáticos servidos pelo Apache em `/var/www/console-n2/static`.

## 6. Segredos
| Segredo | Local | Permissão |
|---|---|---|
| `SECRET_KEY` e variáveis do console | `/etc/console-n2/console.env` | 600 |
| Chave TLS | `/etc/console-n2/tls/console.key` | 600 |
| Chave SSH do console | `~/.ssh/console_n2` (+ `known_hosts_console`) | 600 |
| Segredo HMAC do agente | `~/.lab_agente_segredo` (nobo) e `segredo.txt` (Windows) | 600 / pasta do usuário |
| Chave de cifra das credenciais das VMs | `~/.lab_chave` | 600 |
| Chave privada WireGuard | `/etc/wireguard/servidor.key` | 600 root |

Nenhum destes arquivos está no Git (`.gitignore`); o histórico foi limpo antes do primeiro push.

## 7. Canal de execução com menor privilégio
- Paramiko com `RejectPolicy` e `known_hosts` próprio: servidor não reconhecido ⇒ conexão recusada.
- O console não envia comandos livres: só invoca scripts fixos com argumentos validados **duas vezes** (Python e script).
- Regras `sudo` versionadas em `infra/sudoers/`, validadas com `visudo -cf`.

## 8. Auditoria
- Modelo `AuditoriaEvento`: data/hora, usuário, perfil, IP, recurso, ação, resultado (`sucesso`, `falha`, `recusado`, `negado`, `desconhecido`), detalhes JSON **sanitizados** por `auditoria.sanitizar` (campos sensíveis não são gravados em claro) e correlação com a `Tarefa`.
- **Imutável na aplicação:** alterar ou excluir levanta `ImutavelError`; não há tela de edição.
- Registra: logins, consultas de módulos, toda escrita (antes/depois) e acessos negados (403).
- Consulta com filtros em `/auditoria/` (operador e administrador, todos os servidores; leitor não acessa).
- **Retenção:** sem expurgo automático; preservada no backup do banco. Política proposta para produção: manter 1 ano e exportar antes de qualquer limpeza feita diretamente no banco pelo administrador do sistema.

## 9. Testes e evidências
`servicos/tests_seguranca.py` (limite de login, 429, perfis, escopo, imutabilidade, cookies) e `evidencias/T-SEG-T-AUD.txt`.
