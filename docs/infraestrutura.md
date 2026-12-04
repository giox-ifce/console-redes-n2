# Infraestrutura e topologia

## 1. Topologia

```mermaid
flowchart TB
  subgraph WIN["Host Windows (i5-13420H, 8c/12t, 23,7 GB) – VirtualBox 7.2.16"]
    AG["Agente do laboratório<br/>192.168.56.1:8765 (HMAC-SHA256)"]
  end
  subgraph HO["Rede host-only 192.168.56.0/24"]
  end
  subgraph LAB["Rede interna 'lab' 192.168.100.0/24"]
    UB["Ubuntu servidor-teste<br/>enp0s3 192.168.100.20 (reserva DHCP)<br/>Firefox / Remmina"]
    VMS["VMs do laboratório<br/>(clones vinculados, DHCP, xrdp 3389)"]
  end
  subgraph NOBO["Debian nobo"]
    N3["enp0s3 NAT 10.0.2.15 → Internet"]
    N8["enp0s8 192.168.100.10<br/>BIND9, Kea, Apache, vsftpd, Postfix, Dovecot, SSH"]
    N9["enp0s9 192.168.56.10"]
    CON["Console N2: Apache HTTPS :443 → Gunicorn 127.0.0.1:8001 → Django + SQLite"]
    WG["WireGuard sede ↔ filial<br/>(namespaces de rede + nftables)"]
  end
  N9 --- HO --- AG
  N8 --- LAB
  UB -->|https://console.empresa.test| CON
  CON -->|SSH consolessh + sudo restrito| N8
  CON -->|HTTP + HMAC| AG
  AG -->|VBoxManage| VMS
```

## 2. Endereçamento

| Máquina | Interface | Rede VirtualBox | Endereço | Observação |
|---|---|---|---|---|
| Windows (host) | VirtualBox Host-Only | host-only | 192.168.56.1/24 | Agente do laboratório |
| Debian **nobo** | enp0s3 | NAT | 10.0.2.15 (DHCP do VirtualBox) | Saída para Internet |
| Debian **nobo** | enp0s8 | rede interna `lab` | 192.168.100.10/24 (estático) | Serviços, DNS, DHCP (Kea escuta só aqui) |
| Debian **nobo** | enp0s9 | host-only | 192.168.56.10/24 (estático) | Canal com o agente Windows |
| Ubuntu **servidor-teste** | enp0s3 | rede interna `lab` | 192.168.100.20 (reserva DHCP, MAC 08:00:27:37:62:d4) | Cliente de teste e de administração |
| VMs do laboratório | 1 placa | rede interna `lab` | DHCP do Kea | Acesso RDP |
| Túnel WireGuard | wg (sede/filial) | — | conforme [modulos/vpn.md](modulos/vpn.md) | Incremento exclusivo |

**Nomes DNS (zona `empresa.test`, servidor 192.168.100.10):** `site.empresa.test` (site Apache), `console.empresa.test` (console), demais registros gerenciados pelo próprio console.

## 3. Portas e serviços

| Porta | Protocolo | Serviço | Onde escuta | Quem acessa |
|---|---|---|---|---|
| 22 | TCP | OpenSSH | nobo | Console (usuário `consolessh`, chave dedicada), administradores |
| 21 (+ passivas) | TCP | vsftpd | nobo | Clientes FTP |
| 25 | TCP | Postfix | nobo | Clientes SMTP |
| 53 | TCP/UDP | BIND9 | nobo (127.0.0.1 e 192.168.100.10) | Rede `lab` |
| 67 | UDP | Kea DHCPv4 | nobo, **só enp0s8** (socket raw) | Rede `lab` |
| 80 | TCP | Apache (site) | nobo | Rede `lab` |
| 143 | TCP | Dovecot IMAP | nobo | Clientes de e-mail |
| 443 | TCP | Apache HTTPS (console) | nobo | Navegadores |
| 8001 | TCP | Gunicorn | **127.0.0.1** apenas | Apache (proxy reverso) |
| UDP do WireGuard | UDP | WireGuard | nobo (namespaces) | Par sede/filial — ver [modulos/vpn.md](modulos/vpn.md) |
| 8765 | TCP | Agente do laboratório | Windows 192.168.56.1 (regra de firewall "Lab agente (console N2)") | Somente o nobo |
| 3389 | TCP | xrdp | VMs do laboratório | Usuário dono da VM |

## 4. Recriar as máquinas virtuais

### 4.1 Debian nobo
1. VirtualBox → Nova VM Debian 64-bit (2 vCPU, 2–4 GB RAM, disco 20 GB).
2. Rede: **Placa 1** NAT; **Placa 2** Rede interna, nome `lab`; **Placa 3** Placa de rede exclusiva de hospedeiro (host-only 192.168.56.0/24).
3. Instalar Debian 13 sem ambiente gráfico obrigatório; criar usuário `giovanni` (com `sudo`).
4. `/etc/network/interfaces`:
   ```
   auto enp0s8
   iface enp0s8 inet static
       address 192.168.100.10/24
   auto enp0s9
   iface enp0s9 inet static
       address 192.168.56.10/24
   ```
5. Resolução local: `/etc/resolv.conf` com `nameserver 127.0.0.1` (o `dhclient` da enp0s3 usa `supersede domain-name-servers 127.0.0.1;` em `/etc/dhcp/dhclient.conf`).
6. Instalar os serviços: `sudo apt install bind9 kea-dhcp4-server apache2 vsftpd postfix dovecot-imapd openssh-server wireguard nftables iperf3 python3-venv git`.
7. Seguir [implantacao.md](implantacao.md) para o console.

### 4.2 Ubuntu servidor-teste
1. Nova VM Ubuntu Desktop, **uma placa** em Rede interna `lab`, MAC `08:00:27:37:62:d4` (para casar com a reserva DHCP).
2. Conexão NetworkManager chamada `lab-static` em DHCP (ver migração abaixo).
3. Instalar `remmina remmina-plugin-rdp` (precisa de Internet temporária; ver nota em [modulos/laboratorio-virtual.md](modulos/laboratorio-virtual.md)).

### 4.3 Host Windows
1. VirtualBox 7.2.16, Python 3.13 (`py -3.13`).
2. Pasta `%USERPROFILE%\lab-agente` com `agente.py`, `agente.json` e `segredo.txt` (o mesmo segredo de `~/.lab_agente_segredo` no nobo; **nunca** versionado).
3. Regra de firewall de entrada TCP 8765 restrita a 192.168.56.10, nome "Lab agente (console N2)".
4. Iniciar: `cd $HOME\lab-agente; py -3.13 agente.py`.

### 4.4 Cuidados operacionais
- **Desligue** as VMs normalmente em vez de "salvar estado": restaurar estado salvo já causou (a) enp0s8 do nobo sem responder ARP e (b) PXE-E06 nas VMs. Correção: `sudo ifdown enp0s8; sudo ifup enp0s8; sudo systemctl restart kea-dhcp4-server named` e, nas VMs, desligar e iniciar.
- Se a enp0s3 (NAT) ficar sem rede após restaurar, "desconectar e reconectar o cabo" nas configurações de rede da VM.

## 5. Migração do Ubuntu para DHCP e reversão

**Migrar para DHCP (estado de entrega):**
```bash
# [Ubuntu]
sudo nmcli con mod lab-static ipv4.method auto ipv4.addresses "" ipv4.gateway "" \
  ipv4.dns "" ipv4.dns-search "" ipv4.ignore-auto-dns no ipv4.never-default yes
sudo nmcli con up lab-static
ip -4 addr show enp0s3     # esperado: 192.168.100.20 (reserva)
resolvectl query console.empresa.test
```

**Reverter para estático (contingência se o Kea estiver indisponível):**
```bash
# [Ubuntu]
sudo nmcli con mod lab-static ipv4.method manual ipv4.addresses 192.168.100.20/24 \
  ipv4.dns 192.168.100.10 ipv4.dns-search empresa.test ipv4.never-default yes
sudo nmcli con up lab-static
```
Verificação do lado do servidor: `sudo journalctl -u kea-dhcp4-server -n 30` deve mostrar `DHCP4_LEASE_ALLOC` para o MAC `08:00:27:37:62:d4`.
