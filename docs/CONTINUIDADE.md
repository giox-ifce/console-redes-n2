# Estado do projeto (para retomar em nova conversa)
Atualizado 29/11/2026. Giovanni (individual). Entrega 18/12; meta 05-06/12.
## Ambiente
- Windows 11 + VirtualBox 7.2.16. Debian 13 "nobo" 192.168.100.10 (2 vCPU, 3,8 GiB; enp0s3 NAT 10.0.2.15, enp0s8 rede interna). Ubuntu 26.04 "servidor-teste" 192.168.100.20 (enp0s3 rede interna, NM conexão lab-static, sem internet).
- Debian em sessão "GNOME sobre Xorg" (copiar/colar do VirtualBox).
- Console: ~/console_redes (Django 6.1.3, Python 3.13, SQLite), venv ~/venv, iniciar com ~/ligar.sh (runserver --insecure; segredos exportados no ligar.sh).
- Repo: git@github.com:giox-ifce/console-redes-n2.git (privado). Professor não convidado; tag pendente.
- Canal: paramiko -> consolessh@192.168.100.10 -> sudo -n scripts em /usr/local/sbin (console-hostname, console-dns).
- Debian -> Ubuntu: ssh ubuntu (chave id_ubuntu_lab). Ubuntu tem iperf3, remmina, wireguard-tools, curl, dig.
- Grupos: administrador, operador, leitor; usuários giovanni (superuser), oper1, leitor1.
## Concluído
- Git limpo de segredos. DNS completo (BIND, console, versões, restauração, reconciliação, auditoria, 10 testes, T-DNS-01/02).
- Ubuntu usa DNS 192.168.100.10; /etc/hosts sem *.empresa.test (backup /etc/hosts.bak-n2).
## Próximos passos
1. DHCP Kea na enp0s8 (faixa 100-150, reserva .20, DNS entregue; checar DHCP do VirtualBox antes; migrar Ubuntu com reversão).
2. [FEITO 03/12] Laboratório virtual: agente em %USERPROFILE%\lab-agente (py -3.13 agente.py), executor ~/ligar_executor.sh, base BASE-LINUX-v1 snapshot v2, labadmin para manutenção, testes T-VDI-01..04.
3. VPN WireGuard + experimento.
4. Segurança (HTTPS, limite de login, escopo, auditoria/usuários, SSH independente).
5. Verificar base 5.1-5.3. 6. Documentação + tag entrega-final-n2.
