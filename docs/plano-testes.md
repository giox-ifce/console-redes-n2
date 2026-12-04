# Plano e resultados de testes

## 1. Estratégia
| Nível | O que cobre | Como |
|---|---|---|
| Unitário / integração (automatizado) | Validações, permissões, escopo, idempotência, versões, rollback lógico, segurança de sessão e login | `python manage.py test servicos` (Django `TestCase`, canais remotos simulados com `unittest.mock`) |
| Sistema (real, no laboratório) | Execução ponta a ponta nos serviços reais: BIND, Kea, VirtualBox, WireGuard, Apache, vsftpd, Postfix, Dovecot, SSH | Scripts de evidência executados no nobo, saída gravada em `evidencias/` com data e commit |
| Regressão da base (T-BASE) | Funcionalidades da Parte 1 continuam funcionando | HTTP, FTP com SHA-256, SMTP→IMAP, SSH por chave |
| Experimento (incremento) | Impacto de desempenho da VPN | `infra/experimento/vpn_experimento.py` com iperf3 e ping, repetições e médias |
| Aceitação (apresentação) | Roteiro demonstrado ao professor | Casos de uso UC-01 a UC-12 |

**Critério de aprovação:** todos os testes automatizados OK; cada evidência real com o resultado esperado; nenhuma operação deixando serviço inativo sem rollback.

## 2. Testes automatizados
Arquivos: `tests_dns.py`, `tests_dhcp.py`, `tests_lab.py`, `tests_vpn.py`, `tests_seguranca.py`, `tests_base.py`.
Lista nominal gerada do código: [gerado/testes.md](gerado/testes.md).
Última execução completa: `evidencias/testes-automatizados.txt` (**39 testes, OK**).

## 3. Casos de teste de sistema
| ID | Objetivo | Resultado esperado | Evidência | Situação |
|---|---|---|---|---|
| T-DNS-01 | Criar/alterar registro e resolver | `dig` retorna o novo valor; versão registrada | `evidencias/T-DNS-01*` | Aprovado |
| T-DNS-02 | Valor inválido / falha de validação | Recusado; zona anterior intacta | `evidencias/T-DNS-02*` | Aprovado |
| DHCP-verificação | Kea atende apenas o segmento `lab` | Oferta só na enp0s8 | `evidencias/DHCP-verificacao-segmento*` | Aprovado |
| T-DHCP-01 | Reserva por MAC | Ubuntu recebe 192.168.100.20 | `evidencias/T-DHCP-01*` | Aprovado |
| T-DHCP-02 | Conflito / restauração | Recusa e restauração corretas | `evidencias/T-DHCP-02*` | Aprovado |
| T-VDI-01 a 04 | Ciclo de vida das VMs: criar, ligar, acessar RDP, desligar/destruir, cota e capacidade, reconciliação | Estados verificados no VirtualBox | `evidencias/T-VDI-0*` | Aprovado |
| T-EXT-01, T-EXT-02 | VPN entre redes: túnel e política | Tráfego permitido passa pelo túnel; bloqueado não passa | `evidencias/T-EXT-0*` | Aprovado |
| EXP-VPN | Desempenho com e sem túnel | Vazão/latência medidas e analisadas | `evidencias/EXP-VPN.md`, `.json` | Concluído |
| T-SEG / T-AUD | Login limitado, sessão, perfis, escopo, HTTPS, auditoria imutável | 429, 403 auditado, cookies seguros | `evidencias/T-SEG-T-AUD.txt` | Aprovado |
| T-BASE | 5.1–5.3, SSH por canal local e regressão da base | Configurações aplicadas/recusadas, ações verificadas, SSH recuperado, HTTP/FTP/SMTP/IMAP/SSH ok | `evidencias/T-BASE.txt` | Aprovado |

## 4. Como reexecutar
```bash
# [Debian] aba 2
cd ~/console_redes; eval "$(grep ^export ~/ligar.sh)"
~/venv/bin/python manage.py test servicos -v 2 2>&1 | tail -60
~/venv/bin/python manage.py shell -c "exec(open('/tmp/tbase.py').read())"   # T-BASE (script em evidencias/T-BASE.txt)
```
