#!/bin/bash
# Instala o par "filial" no Ubuntu: configuracao baixada do console + rede simulada da filial (namespace 192.168.200.0/24)
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
CONF=${1:-/home/vboxuser/Downloads/filial.conf}
[ -f "$CONF" ] || { echo "ERRO: $CONF nao encontrado (baixe a configuracao no console)"; exit 1; }
install -d -m 700 /etc/wireguard
install -m 600 -o root -g root "$CONF" /etc/wireguard/wg0.conf
shred -u "$CONF" && echo "copia baixada apagada de Downloads (chave privada so em /etc/wireguard, 600)"
cat > /usr/local/sbin/vpn-filial <<'SH'
#!/bin/bash
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
case "${1:-}" in
  start)
    ip netns list | grep -qw filial || ip netns add filial
    ip link show veth-filial >/dev/null 2>&1 || ip link add veth-filial type veth peer name eth0 netns filial
    ip addr replace 192.168.200.1/24 dev veth-filial
    ip link set veth-filial up
    ip -n filial link set lo up
    ip -n filial addr replace 192.168.200.10/24 dev eth0
    ip -n filial link set eth0 up
    ip -n filial route replace default via 192.168.200.1
    sysctl -qw net.ipv4.ip_forward=1 ;;
  stop)
    ip link del veth-filial 2>/dev/null || true
    ip netns del filial 2>/dev/null || true ;;
  *) echo "uso: vpn-filial start|stop"; exit 2 ;;
esac
SH
chmod 755 /usr/local/sbin/vpn-filial
cat > /etc/systemd/system/vpn-filial.service <<'UNIT'
[Unit]
Description=VPN N2: rede simulada da filial (namespace)
After=network-online.target
Wants=network-online.target
Before=wg-quick@wg0.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/vpn-filial start
ExecStop=/usr/local/sbin/vpn-filial stop

[Install]
WantedBy=multi-user.target
UNIT
echo 'net.ipv4.ip_forward = 1' > /etc/sysctl.d/90-vpn.conf
systemctl daemon-reload
systemctl enable --now vpn-filial.service wg-quick@wg0.service
sleep 3
systemctl is-active vpn-filial wg-quick@wg0
wg show wg0
