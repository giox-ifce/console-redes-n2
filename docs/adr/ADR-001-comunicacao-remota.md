# ADR-001 – Comunicação entre console e servidor
Contexto: o console precisa executar ações administrativas sem root e sem comando livre.
Alternativas: (a) sudo direto pela aplicação; (b) SSH com usuário técnico + sudo restrito a scripts fixos; (c) agente HTTP próprio.
Decisão: (b). Paramiko com chave dedicada, known_hosts próprio e RejectPolicy; consolessh só tem NOPASSWD para scripts em /usr/local/sbin; argumentos estruturados e revalidados no script.
Consequências: canal autenticado, auditável e de privilégio mínimo. Parar o SSH corta o canal; o controle do próprio SSH exigirá mecanismo independente (módulo de segurança). Timeout = resultado desconhecido + reconciliação.
