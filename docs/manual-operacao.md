# Manual de operação

## 1. Ligar o ambiente (ordem)
1. **Windows:** abrir o VirtualBox; iniciar o agente: `cd $HOME\lab-agente; py -3.13 agente.py`.
2. **Debian nobo:** iniciar a VM e conferir:
   ```bash
   systemctl is-active named kea-dhcp4-server apache2 console-n2 console-n2-executor vsftpd postfix dovecot ssh vpn-redes
   ip -4 addr show enp0s8    # 192.168.100.10
   ```
3. **Ubuntu servidor-teste:** iniciar; conferir `ip -4 addr` (192.168.100.20) e abrir `https://console.empresa.test`.

## 2. Desligar
Desligar as VMs do laboratório pelo painel, depois Ubuntu e nobo com **Desligar** (evitar "salvar estado", ver [infraestrutura.md §4.4](infraestrutura.md#44-cuidados-operacionais)). Parar o agente com Ctrl+C.

## 3. Tarefas do dia a dia
| Tarefa | Onde | Observação |
|---|---|---|
| Ver saúde geral | Painel inicial e **Serviços (base)** | Verde = ativo e porta respondendo |
| Reiniciar um serviço | Serviços (base) → Reiniciar | Mensagem "Concluído e verificado" |
| Criar nome DNS | DNS → novo registro | Aparece em nova versão; testar com `dig @192.168.100.10 nome.empresa.test` |
| Reservar IP | DHCP → nova reserva | Cliente precisa renovar (`nmcli con up`) |
| Criar VM de laboratório | Laboratório virtual → Solicitar | Aguardar estado "ligada" e IP; acessar pelo Remmina com a credencial mostrada |
| Ver/operar túnel | VPN (WireGuard) | Handshake recente indica túnel ativo |
| Alterar limite de serviço | Serviços (base) → Configurações | Só administrador; há **Restaurar** |
| Investigar | Auditoria (filtros) e Serviços (base) → Logs | |
| Criar usuário/escopo | Usuários | Escolher perfil e servidores |

## 4. Diagnóstico rápido
| Sintoma | Causa provável | Ação |
|---|---|---|
| Navegador não abre `console.empresa.test` | DNS do cliente ou Apache | `resolvectl query console.empresa.test`; `systemctl status apache2 console-n2` |
| "502 Bad Gateway" | Gunicorn parado | `sudo systemctl restart console-n2`; `journalctl -u console-n2 -n 50` |
| Estados "desconhecido" em tudo | Canal SSH indisponível | `systemctl status ssh`; se parado, Serviços (base) → SSH → Iniciar (canal local) ou aguardar o religamento de 180 s |
| "Dados desatualizados" | Polling sem resposta | Recarregar a página; verificar console-n2 |
| Ubuntu sem IP | enp0s8 do nobo após restaurar estado; Kea | `sudo ifdown enp0s8; sudo ifup enp0s8; sudo systemctl restart kea-dhcp4-server named` |
| VM do laboratório não cria | Agente Windows parado ou firewall | Iniciar o agente; regra "Lab agente (console N2)"; tarefa fica "desconhecida" e é reconciliada |
| VM com PXE-E06 | Retomada de estado salvo | Desligar e iniciar a VM |
| Login bloqueado (429) | 5 falhas em 15 min | Aguardar 15 min (evento visível na auditoria) |
| Aviso de certificado | Certificado autoassinado | Esperado no laboratório; importar `console.crt` como confiável no Firefox se desejar |

## 5. Logs
- Console: `journalctl -u console-n2 -u console-n2-executor`
- Serviços: aba **Logs** do painel ou `journalctl -u <serviço>`
- Apache: `/var/log/apache2/`
- Auditoria funcional: página **Auditoria**

## 6. Contingência
Se o console estiver fora do ar, administrar pelo console da VM no VirtualBox (login `giovanni`). Os scripts podem ser chamados diretamente, por exemplo `sudo console-servico estado ssh` — mantêm as mesmas validações e rollback.
