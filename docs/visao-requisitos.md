# Visão e requisitos

## 1. Visão

**Problema.** Administrar os serviços de rede de um pequeno ambiente (DNS, DHCP, máquinas virtuais de laboratório, VPN entre sede e filial e os serviços básicos do servidor) exige acesso de root por SSH, edição manual de arquivos e comandos sem registro. Um erro de digitação derruba um serviço; não há trilha de quem mudou o quê.

**Solução.** Um console web que oferece apenas **operações pré-definidas e validadas**, executadas por **scripts fixos** com privilégio mínimo, com **confirmação explícita**, **verificação do resultado**, **rollback automático** em falha e **auditoria imutável**.

**Usuários.**

| Perfil | Quem é | O que precisa |
|---|---|---|
| Administrador | Responsável pela infraestrutura | Tudo, inclusive configurações sensíveis, usuários e auditoria |
| Operador | Técnico de suporte | Operar serviços e recursos **no escopo de servidores atribuído** |
| Leitor | Gestão / auditoria | Ver estados e históricos, sem alterar nada |

**Escopo.** Servidor Debian `nobo` (192.168.100.10) e host de virtualização Windows (VirtualBox). Fora do escopo: alta disponibilidade, múltiplos servidores reais além de `nobo` e `host`, certificados de AC pública.

## 2. Requisitos funcionais

| ID | Requisito |
|---|---|
| RF-01 | Autenticar usuários e aplicar perfis (administrador, operador, leitor) |
| RF-02 | Restringir operadores aos servidores do seu escopo (`nobo`, `host`) |
| RF-03 | DNS: listar, criar, alterar e excluir registros da zona `empresa.test` com validação, versões e restauração |
| RF-04 | DHCP: gerenciar reservas por MAC no Kea com validação, versões e restauração |
| RF-05 | Laboratório: solicitar, ligar, desligar e destruir VMs a partir de imagens base, respeitando cota e capacidade, com acesso RDP |
| RF-06 | **VPN (exclusivo)**: túnel WireGuard entre as redes da sede e da filial, com política de tráfego, estado e operação pelo console |
| RF-07 | Serviços da base: consultar estado e iniciar/parar/reiniciar Apache, FTP, SMTP, IMAP e SSH com verificação posterior |
| RF-08 | Serviços da base: alterar uma configuração validada de cada serviço, com versões e restauração (somente administrador) |
| RF-09 | Exibir fila do Postfix e logs por serviço com filtro e paginação |
| RF-10 | Manter o controle do SSH por canal independente do próprio SSH |
| RF-11 | Registrar em auditoria imutável toda ação, consulta relevante e acesso negado |
| RF-12 | Gerenciar usuários e perfis (administrador) |
| RF-13 | Tornar operações idempotentes (chave por formulário) e reconciliar resultados desconhecidos |

## 3. Requisitos não funcionais

| ID | Categoria | Requisito |
|---|---|---|
| RNF-01 | Segurança | HTTPS com HSTS; cookies `Secure`, `HttpOnly`, `SameSite=Lax`; CSRF em todo POST |
| RNF-02 | Segurança | Limite de 5 falhas de login em 15 min por usuário (HTTP 429); sessão expira com 15 min de inatividade e 8 h absolutas |
| RNF-03 | Segurança | Menor privilégio: sem comandos livres; `sudo` restrito a scripts fixos; chave SSH dedicada com host verificado (`RejectPolicy`) |
| RNF-04 | Segurança | Nenhum segredo no Git (arquivos de ambiente e chaves fora do repositório) |
| RNF-05 | Confiabilidade | Toda alteração: validar → copiar anterior → aplicar → confirmar → rollback em falha; tempo esgotado vira estado **desconhecido**, nunca sucesso presumido |
| RNF-06 | Usabilidade | Confirmação informando servidor, serviço, ação e consequência; estado atualizado a cada 5 s; aviso de dados desatualizados |
| RNF-07 | Observabilidade | Cada tarefa registra identificador, usuário, duração e resultado verificado |
| RNF-08 | Reprodutibilidade | Implantação documentada a partir de um clone limpo; versões fixadas em `requirements.txt` |
| RNF-09 | Desempenho (VPN) | Medir vazão e latência com e sem túnel e documentar o impacto (experimento EXP-VPN) |

## 4. Rastreabilidade

| Requisito | Implementação | Testes automatizados | Evidência |
|---|---|---|---|
| RF-01, RNF-02 | `servicos/seguranca.py`, `servicos/permissoes.py`, `registration/login.html` | `servicos/tests_seguranca.py` | `evidencias/T-SEG-T-AUD.txt` |
| RF-02 | `Servidor` (models), `permissoes.papel_requerido(servidor=…)` | `tests_seguranca`, `tests_vpn`, `tests_base` | `T-SEG-T-AUD.txt` |
| RF-03 | `servicos/dns.py`, `views_dns.py`, `infra/scripts/console-dns` | `servicos/tests_dns.py` | `T-DNS-01`, `T-DNS-02` |
| RF-04 | `servicos/dhcp.py`, `views_dhcp.py`, `infra/scripts/console-dhcp` | `servicos/tests_dhcp.py` | `T-DHCP-01`, `T-DHCP-02`, `DHCP-verificacao-segmento` |
| RF-05 | `servicos/lab.py`, `agente.py`, `views_lab.py`, `executor_lab`, `infra/agente/` | `servicos/tests_lab.py` | `T-VDI-01` a `T-VDI-04` |
| RF-06, RNF-09 | `servicos/vpn.py`, `views_vpn.py`, `infra/scripts/console-vpn`, `vpn-redes`, `politica-vpn.nft` | `servicos/tests_vpn.py` | `T-EXT-01`, `T-EXT-02`, `EXP-VPN.md` |
| RF-07 a RF-10 | `servicos/base.py`, `views_base.py`, `infra/scripts/console-servico` | `servicos/tests_base.py` | `T-BASE.txt` |
| RF-11 | `AuditoriaEvento` (imutável), `servicos/auditoria.py`, `views_admin.auditoria_view` | `tests_seguranca` | `T-SEG-T-AUD.txt` |
| RF-12 | `views_admin.usuarios_view` | `tests_seguranca` | `T-SEG-T-AUD.txt` |
| RF-13 | `Tarefa` (chave única), `lab.reconciliar`, `base.acao` | `tests_lab`, `tests_base` | `T-VDI-*`, `T-BASE.txt` |
| RNF-01 | `settings.py` (bloco HTTPS), `infra/config/apache-console-n2.conf` | `tests_seguranca` | `T-SEG-T-AUD.txt` |
| RNF-03 | `infra/sudoers/*`, `servicos/remoto.py` | — (inspeção) | `infra/sudoers/` |
| RNF-05 | scripts `console-*` (backup/validação/confirmação), `Tarefa.estado = desconhecido` | `tests_dns`, `tests_dhcp`, `tests_base` | `T-BASE.txt` (segunda barreira, rollback) |

Os nomes exatos de cada teste estão em [gerado/testes.md](gerado/testes.md).
