# Console de Administração de Redes – Projeto Final N2

**Disciplina:** Redes de Computadores II · Engenharia de Software (S4) · IFCE Campus Acopiara
**Autor:** Giovanni (trabalho individual)
**Incremento exclusivo:** Incremento 4 – Opção 3: **VPN entre redes (WireGuard)**
**Versão de entrega:** tag `entrega-final-n2`

Console web (Django) para administrar, de forma segura e auditável, os serviços de rede do servidor Debian **nobo**: DNS (BIND9), DHCP (Kea), laboratório virtual (VirtualBox), VPN entre redes (WireGuard) e os serviços da base (Apache, FTP, SMTP, IMAP e SSH).

## Funcionalidades

| Módulo | O que faz | Documento |
|---|---|---|
| Autenticação e perfis | Login com limite de tentativas, sessão com expiração, perfis administrador/operador/leitor, escopo por servidor | [docs/modulos/seguranca.md](docs/modulos/seguranca.md) |
| DNS | Registros validados, versões, aplicação com validação do BIND e restauração | [docs/modulos/dns.md](docs/modulos/dns.md) |
| DHCP | Reservas por MAC no Kea, validação, versões e restauração | [docs/modulos/dhcp.md](docs/modulos/dhcp.md) |
| Laboratório virtual | Solicitar, ligar, desligar e destruir VMs (clones vinculados) com cota, capacidade e acesso RDP | [docs/modulos/laboratorio-virtual.md](docs/modulos/laboratorio-virtual.md) |
| **VPN entre redes (exclusivo)** | Túnel WireGuard sede↔filial, política nftables, estado e experimento de desempenho | [docs/modulos/vpn.md](docs/modulos/vpn.md) |
| Serviços da base | Estado, iniciar/parar/reiniciar com verificação, configurações validadas com versões, fila do Postfix, logs, SSH controlado por canal independente | [docs/modulos/servicos-base.md](docs/modulos/servicos-base.md) |
| Auditoria | Eventos imutáveis de todas as ações, consultas e acessos negados | [docs/modulos/seguranca.md](docs/modulos/seguranca.md) |

## Mapa da documentação (seção 9 do enunciado)

| Item | Documento |
|---|---|
| Visão, requisitos e rastreabilidade | [docs/visao-requisitos.md](docs/visao-requisitos.md) |
| Casos de uso | [docs/casos-de-uso.md](docs/casos-de-uso.md) |
| Infraestrutura e topologia (endereçamento, portas, recriação das VMs, migração DHCP) | [docs/infraestrutura.md](docs/infraestrutura.md) |
| Arquitetura (componentes e implantação) | [docs/arquitetura.md](docs/arquitetura.md) |
| Modelo de dados | [docs/modelo-dados.md](docs/modelo-dados.md) e [docs/gerado/modelo-dados.md](docs/gerado/modelo-dados.md) |
| Contrato da API | [docs/api.md](docs/api.md) e [docs/gerado/rotas-e-permissoes.md](docs/gerado/rotas-e-permissoes.md) |
| Matriz de permissões | [docs/permissoes.md](docs/permissoes.md) |
| Manual de operação | [docs/manual-operacao.md](docs/manual-operacao.md) |
| Implantação a partir de um clone limpo, backup e rollback | [docs/implantacao.md](docs/implantacao.md) |
| Plano e resultados de testes | [docs/plano-testes.md](docs/plano-testes.md) e [evidencias/](evidencias/) |
| Decisões de arquitetura | [docs/adr/](docs/adr/) |
| Checklist de conformidade | [docs/checklist-conformidade.md](docs/checklist-conformidade.md) |

Os arquivos em `docs/gerado/` são produzidos **a partir do código** por `docs/ferramentas/gerar_docs.py`, para que rotas, permissões e modelo de dados nunca divirjam da implementação.

## Início rápido (ambiente já implantado)

```bash
# Debian (nobo)
sudo systemctl start console-n2 console-n2-executor apache2
systemctl is-active console-n2 console-n2-executor apache2
```
Acesse `https://console.empresa.test` (certificado autoassinado do laboratório) a partir do Ubuntu **servidor-teste** ou de qualquer máquina que resolva `empresa.test` pelo DNS do nobo.

Implantação do zero: ver [docs/implantacao.md](docs/implantacao.md).

## Tecnologias

Python 3.13 · Django 6.1 · SQLite · Gunicorn · Apache 2 (HTTPS, proxy reverso) · Paramiko (SSH) · BIND9 · Kea DHCPv4 · VirtualBox 7.2 (VBoxManage, agente Windows com HMAC-SHA256) · WireGuard · nftables · systemd · Debian 13 / Ubuntu.

## Segurança em uma linha

Nenhum segredo no repositório; o console não executa comandos livres: só **scripts fixos** em `/usr/local/sbin`, autorizados por regras `sudo` restritas, sempre com **validação, cópia da configuração anterior, confirmação e rollback**, e tudo **auditado**.
