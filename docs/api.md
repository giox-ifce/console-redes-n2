# Contrato da API e das rotas

A interface é server-side (HTML) com **endpoints JSON somente leitura** para o polling dos painéis. Todas as escritas são **POST de formulário** com CSRF. A lista completa de rotas, métodos, nomes e permissões é **gerada do código** em [gerado/rotas-e-permissoes.md](gerado/rotas-e-permissoes.md).

## Regras gerais

| Item | Regra |
|---|---|
| Transporte | Somente HTTPS (`https://console.empresa.test`), com HSTS; o Gunicorn escuta só em 127.0.0.1 |
| Autenticação | Cookie de sessão (`Secure`, `HttpOnly`, `SameSite=Lax`). Sem sessão: redireciona para `/accounts/login/` (o JavaScript detecta `redirected` e mostra "Sessão expirada") |
| Autorização | Perfil + escopo de servidor; negação ⇒ **403** e evento `acesso/negado` na auditoria |
| Escrita | `POST` + `csrfmiddlewaretoken` + `idem` (32 hex) quando a operação é idempotente. Repetir o mesmo `idem` devolve a tarefa original sem executar de novo |
| Respostas de escrita | Redirect (PRG) para a página do módulo com mensagem: sucesso verificado, recusado (com motivo) ou falha/desconhecido |
| Polling | Endpoints `GET /api/...` não renovam a inatividade da sessão |
| Limite de login | 5 falhas / 15 min por usuário ⇒ **429** |

## Códigos de estado

| Código | Quando |
|---|---|
| 200 | Consulta ok |
| 302 | Após POST (PRG) ou sem sessão |
| 403 | Perfil/escopo insuficiente ou CSRF inválido |
| 404 | Objeto inexistente (ex.: versão para restaurar) |
| 405 | Método errado (ex.: GET numa rota `require_POST`) |
| 429 | Login bloqueado temporariamente |

## Exemplo: estado dos serviços da base

`GET /api/servicos-base/estado/` — perfil mínimo: leitor.

```json
{
  "coletado_em": "14:05:31",
  "origem": "systemctl + teste TCP da porta no servidor (SSH; o SSH pelo canal local)",
  "servicos": [
    {"id": "vsftpd", "nome": "FTP – vsftpd", "porta": 21, "situacao": "ativo", "sub": "running",
     "desde": "Fri 2026-12-04 12:31:49 -03", "saude": "ok", "religamento": "", "canal": "ssh"},
    {"id": "ssh", "nome": "SSH – OpenSSH", "porta": 22, "situacao": "inativo", "sub": "dead",
     "desde": "…", "saude": "falha", "religamento": "active", "canal": "local"}
  ],
  "fila": {"mensagens": 0, "resumo": "Mail queue is empty"}
}
```
`situacao` ∈ `ativo | inativo | falha | iniciando | parando | recarregando | desconhecido`; `saude` ∈ `ok | falha | ?`.

## Exemplo: operação sobre serviço

`POST /servicos/acao/` — perfil: operador com escopo `nobo`.

| Campo | Valores |
|---|---|
| `unidade` | `apache2`, `vsftpd`, `postfix`, `dovecot`, `ssh` |
| `op` | `start`, `stop`, `restart` (`apache2` + `stop` é recusado) |
| `idem` | 32 caracteres hexadecimais |

Resultado: `Tarefa` com `estado` `concluida` (estado e porta verificados), `falha` ou `desconhecido` (tempo esgotado).

## Exemplo: configuração validada

`POST /servicos/config/` — perfil: administrador. Campos `parametro` e `valor` (inteiro):

| `parametro` | Faixa |
|---|---|
| `vsftpd_max_clients` | 1–200 |
| `postfix_message_size_limit` | 1 048 576–52 428 800 |
| `dovecot_imap_conexoes` | 1–50 |
| `ssh_max_auth_tries` | 1–10 |

`POST /servicos/config/<id>/restaurar/` reaplica o valor anterior da versão `<id>` pelo mesmo fluxo.

## Interface privilegiada (scripts)

Os scripts são o contrato entre o console e o sistema operacional. Exemplo `console-servico`:

| Subcomando | Saída | Códigos |
|---|---|---|
| `estado <unidade>` | `ativo=`, `sub=`, `desde=`, `saude=`, (`religamento_armado=`) | 0 / 2 |
| `acao <unidade> <start\|stop\|restart>` | `ativo=`, `saude=` após a operação | 0 / 2 / 3 (recusado) |
| `logs <unidade> <n>` | linhas do journal | 0 / 2 |
| `fila` | `mensagens=` + resumo | 0 |
| `cfg-ler <parametro>` | `valor=` | 0 / 2 |
| `cfg-aplicar <parametro> <valor>` | `OK valor=` ou `ERRO etapa=… rollback=feito` | 0 / 2 / 3 (recusado, nada alterado) / 4 (falha na confirmação, anterior restaurada) |

## Agente do laboratório (Windows)

HTTP em `192.168.56.1:8765`, corpo JSON assinado com **HMAC-SHA256** (segredo compartilhado fora do Git; requisição sem assinatura válida é rejeitada). Operações: criar clone vinculado, ligar, desligar, destruir, consultar estado e *guest properties*. Detalhes em [modulos/laboratorio-virtual.md](modulos/laboratorio-virtual.md).
