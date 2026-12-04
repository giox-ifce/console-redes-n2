# Modelo de dados (gerado do código)

Gerado por `docs/ferramentas/gerar_docs.py`. Não editar à mão.

## AlteracaoHostname

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| usuario | CharField |  |  |  |
| original | CharField |  |  |  |
| novo | CharField |  |  |  |
| criado | DateTimeField |  |  |  |
| restaurado | BooleanField |  |  |  |

## AuditoriaEvento

Trilha persistente. O painel nao edita nem exclui (protecao de aplicacao, nao inviolabilidade).

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| instante | DateTimeField |  |  |  |
| usuario | CharField |  |  |  |
| perfil | CharField |  |  |  |
| recurso | CharField |  |  |  |
| acao | CharField |  |  |  |
| resultado | CharField |  |  |  |
| correlacao | UUIDField |  |  |  |
| detalhes | JSONField |  |  |  |
| origem_ip | GenericIPAddressField | sim |  |  |

## Tarefa

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | UUIDField |  | sim |  |
| chave | CharField |  | sim |  |
| recurso | CharField |  |  |  |
| acao | CharField |  |  |  |
| usuario | ForeignKey |  |  | → User |
| estado | CharField |  |  | solicitada, execucao, concluida, falha, desconhecido |
| parametros | JSONField |  |  |  |
| resultado | TextField |  |  |  |
| criada | DateTimeField |  |  |  |
| iniciada | DateTimeField | sim |  |  |
| finalizada | DateTimeField | sim |  |  |
| duracao_ms | PositiveIntegerField | sim |  |  |

## DnsRegistro

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| zona | CharField |  |  | direta, reversa |
| nome | CharField |  |  |  |
| tipo | CharField |  |  |  |
| valor | CharField |  |  |  |
| prioridade | PositiveIntegerField | sim |  |  |
| ttl | PositiveIntegerField | sim |  |  |
| protegido | BooleanField |  |  |  |

## DnsVersao

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| zona | CharField |  |  | direta, reversa |
| serial | BigIntegerField |  |  |  |
| conteudo | TextField |  |  |  |
| registros | JSONField |  |  |  |
| situacao | CharField |  |  | pendente, aplicada, recusada, falha, desconhecida |
| origem | CharField |  |  |  |
| motivo | CharField |  |  |  |
| criada | DateTimeField |  |  |  |
| usuario | ForeignKey | sim |  | → User |
| tarefa | ForeignKey | sim |  | → Tarefa |

## DhcpReserva

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| mac | CharField |  | sim |  |
| ip | GenericIPAddressField |  | sim |  |
| hostname | CharField |  |  |  |
| descricao | CharField |  |  |  |

## DhcpVersao

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| numero | PositiveIntegerField |  |  |  |
| conteudo | TextField |  |  |  |
| sha256 | CharField |  |  |  |
| reservas | JSONField |  |  |  |
| situacao | CharField |  |  | pendente, aplicada, recusada, falha, desconhecida |
| origem | CharField |  |  |  |
| motivo | CharField |  |  |  |
| criada | DateTimeField |  |  |  |
| usuario | ForeignKey | sim |  | → User |
| tarefa | ForeignKey | sim |  | → Tarefa |

## CapacidadeLab

Linha unica usada como trava de escrita na admissao (serializa reservas concorrentes).

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| versao | PositiveIntegerField |  |  |  |

## ImagemBase

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| nome | CharField |  |  |  |
| versao | CharField |  |  |  |
| snapshot | CharField |  |  |  |
| sha256 | CharField |  |  |  |
| sistema | CharField |  |  |  |
| descricao | CharField |  |  |  |
| publicada_em | DateField |  |  |  |
| ativa | BooleanField |  |  |  |

## PerfilVM

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| nome | CharField |  | sim |  |
| cpus | PositiveSmallIntegerField |  |  |  |
| memoria_mb | PositiveIntegerField |  |  |  |
| descricao | CharField |  |  |  |

## InstanciaVM

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| opid | CharField |  | sim |  |
| nome | CharField |  | sim |  |
| hostname | CharField |  |  |  |
| dono | ForeignKey |  |  | → User |
| perfil | ForeignKey |  |  | → PerfilVM |
| imagem | ForeignKey |  |  | → ImagemBase |
| mac | CharField |  | sim |  |
| ip | GenericIPAddressField | sim |  |  |
| uuid_vbox | CharField |  |  |  |
| senha_cifrada | TextField |  |  |  |
| estado | CharField |  |  | solicitada, criando, iniciando, disponivel, desligada, falha, excluindo, excluida |
| reserva_ativa | BooleanField |  |  |  |
| pronta_em_s | PositiveIntegerField | sim |  |  |
| erro | CharField |  |  |  |
| criada | DateTimeField |  |  |  |
| atualizada | DateTimeField |  |  |  |

## EventoInstancia

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| instancia | ForeignKey |  |  | → InstanciaVM |
| de | CharField |  |  |  |
| para | CharField |  |  |  |
| detalhe | CharField |  |  |  |
| instante | DateTimeField |  |  |  |

## VpnPar

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| nome | CharField |  | sim |  |
| chave_publica | CharField |  | sim |  |
| ip_tunel | GenericIPAddressField |  | sim |  |
| redes | CharField |  |  |  |
| keepalive | PositiveSmallIntegerField |  |  |  |
| chave_privada_cifrada | TextField |  |  |  |
| baixado_em | DateTimeField | sim |  |  |
| ativo | BooleanField |  |  |  |
| criado_por | ForeignKey |  |  | → User |
| criado | DateTimeField |  |  |  |
| revogado_em | DateTimeField | sim |  |  |

## VpnVersao

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| numero | PositiveIntegerField |  |  |  |
| conteudo | TextField |  |  |  |
| sha256 | CharField |  |  |  |
| pares | JSONField |  |  |  |
| situacao | CharField |  |  | pendente, aplicada, recusada, falha, desconhecida |
| origem | CharField |  |  |  |
| motivo | CharField |  |  |  |
| criada | DateTimeField |  |  |  |
| usuario | ForeignKey | sim |  | → User |
| tarefa | ForeignKey | sim |  | → Tarefa |

## Servidor

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| nome | CharField |  | sim |  |
| endereco | CharField |  |  |  |
| descricao | CharField |  |  |  |
| operadores | ManyToManyField |  |  | → User |

## ConfigVersao

| Campo | Tipo | Nulo | Único | Relação / opções |
|---|---|:-:|:-:|---|
| id | BigAutoField |  | sim |  |
| parametro | CharField |  |  |  |
| valor | BigIntegerField |  |  |  |
| anterior | BigIntegerField | sim |  |  |
| situacao | CharField |  |  | aplicada, recusada, falha, desconhecida |
| motivo | CharField |  |  |  |
| origem | CharField |  |  |  |
| usuario | ForeignKey | sim |  | → User |
| criada | DateTimeField |  |  |  |
