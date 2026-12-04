# Modelo de dados

Banco: SQLite (`db.sqlite3`), `transaction_mode IMMEDIATE` e `timeout 20` para serializar escritas concorrentes. A lista completa de campos, tipos e restrições é **gerada do código** em [gerado/modelo-dados.md](gerado/modelo-dados.md).

```mermaid
erDiagram
  USER ||--o{ AUDITORIAEVENTO : "registra"
  USER ||--o{ TAREFA : "solicita"
  USER }o--o{ SERVIDOR : "operadores (escopo)"
  DNSREGISTRO ||..o{ DNSVERSAO : "estado versionado"
  DHCPRESERVA ||..o{ DHCPVERSAO : "estado versionado"
  IMAGEMBASE ||--o{ INSTANCIAVM : "origem"
  PERFILVM ||--o{ INSTANCIAVM : "recursos"
  USER ||--o{ INSTANCIAVM : "dono"
  INSTANCIAVM ||--o{ EVENTOINSTANCIA : "histórico"
  VPNPAR ||..o{ VPNVERSAO : "estado versionado"
  USER ||--o{ CONFIGVERSAO : "altera"
  CAPACIDADELAB ||..|| INSTANCIAVM : "limita"
```

| Entidade | Papel | Regras importantes |
|---|---|---|
| `AuditoriaEvento` | Trilha de auditoria | **Imutável**: `save()` em registro existente e `delete()` levantam `ImutavelError`; detalhes sanitizados (sem senhas/segredos) |
| `Tarefa` | Operação rastreável | `id` UUID; `chave` **única** (idempotência); `recurso`, `acao`, `estado` ∈ solicitada/execução/concluída/falha/desconhecido; duração e resultado verificado |
| `Servidor` | Escopo de operação | `nome` (`nobo`, `host`), `endereco`, M2M `operadores` |
| `DnsRegistro` / `DnsVersao` | Registros da zona e snapshots aplicados | Versão guarda o conteúdo aplicado, situação e motivo; restaurável |
| `DhcpReserva` / `DhcpVersao` | Reservas por MAC e snapshots | MAC e IP únicos; versão restaurável |
| `CapacidadeLab` | Limites do host | 4 vCPU, 6144 MiB (configurável em `settings.LAB_*`) |
| `ImagemBase` | Imagem a clonar | só uma `ativa=True` usada para novas VMs (v2) |
| `PerfilVM` | vCPU/RAM por perfil | catálogo criado por `lab_catalogo` |
| `InstanciaVM` / `EventoInstancia` | VM do usuário e seu histórico | cota de 1 VM ativa por usuário; credencial de acesso cifrada (`lab.cifrar`) |
| `VpnPar` / `VpnVersao` | Pares WireGuard e versões | chave privada do servidor fora do banco (`/etc/wireguard/servidor.key`) |
| `ConfigVersao` | Versões das configurações da base | `parametro`, `valor`, `anterior`, `situacao` ∈ aplicada/recusada/falha/desconhecida, `origem` (alterar / restaurar versão #N) |
| `AlteracaoHostname` | Histórico da Parte 1 | mantido por compatibilidade |

**Retenção.** Não há expurgo automático: auditoria, tarefas e versões são mantidas por todo o semestre e entram no backup do banco ([implantacao.md](implantacao.md#backup)).
