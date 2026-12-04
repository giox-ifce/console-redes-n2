# Checklist de conformidade com o PDF
| Item | Situação |
|---|---|
| Repositório remoto, .gitignore, .env.example, histórico | Feito (falta convite ao professor e tag final) |
| 8.1 DNS + T-DNS-01/02 | Feito |
| 8.2 DHCP | Pendente |
| 8.3 Laboratório virtual + T-VDI-01..04 | Feito |
| 8.4 VPN WireGuard + T-EXT-01/02 + experimento | Feito (validação do professor pendente) |
| 7 Segurança (HTTPS, limite de login, escopo, telas de auditoria e usuários) | Parcial |
| 5.1–5.3 Ciclo de vida e configurações FTP/e-mail/SSH, fila Postfix | Verificar |
| 6 Controle do SSH independente | Pendente |
| 9 Documentação | Em andamento |

## Atualização final (04/12/2026)

| Item do enunciado | Situação | Onde |
|---|---|---|
| Base 5.1 – estado e ciclo de vida verificado | ✅ | `docs/modulos/servicos-base.md`, `evidencias/T-BASE.txt` |
| Base 5.2 – configuração validada por serviço, versões e restauração | ✅ | idem |
| Base 5.3 – fila do Postfix e logs com filtro/paginação | ✅ | idem |
| Seção 6 – controle do SSH independente do SSH | ✅ | `docs/adr/ADR-005-canal-local-ssh.md` |
| Segurança, sessões, HTTPS e auditoria | ✅ | `docs/modulos/seguranca.md`, `evidencias/T-SEG-T-AUD.txt` |
| 9 – README | ✅ | `README.md` |
| 9 – Visão, requisitos e rastreabilidade | ✅ | `docs/visao-requisitos.md` |
| 9 – Casos de uso | ✅ | `docs/casos-de-uso.md` |
| 9 – Infraestrutura, topologia, endereçamento, portas, recriação das VMs, migração DHCP | ✅ | `docs/infraestrutura.md` |
| 9 – Arquitetura (componentes e implantação) | ✅ | `docs/arquitetura.md` |
| 9 – Modelo de dados | ✅ | `docs/modelo-dados.md`, `docs/gerado/modelo-dados.md` |
| 9 – Contrato da API | ✅ | `docs/api.md`, `docs/gerado/rotas-e-permissoes.md` |
| 9 – Matriz de permissões | ✅ | `docs/permissoes.md` |
| 9 – Manual de operação | ✅ | `docs/manual-operacao.md` |
| 9 – Implantação de clone limpo, versões, backup e rollback | ✅ | `docs/implantacao.md` |
| 9 – Plano e resultados de testes | ✅ | `docs/plano-testes.md`, `evidencias/testes-automatizados.txt` |
| Tag de entrega | ✅ | `entrega-final-n2` |
