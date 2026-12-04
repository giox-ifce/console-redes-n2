# Registro do serviço exclusivo (seção 8.4)
- Responsável: Giovanni (projeto individual)
- Categoria: 3 – VPN entre redes
- Software: WireGuard (wireguard-tools), nftables, iperf3
- Problema: interligar com segurança a rede de uma filial (192.168.200.0/24) à rede de serviços da sede (172.16.10.0/24), com acesso restrito por política e revogável pelo console.
- Operações do console: listar pares e estado (handshake, tráfego), criar par (chaves e IP do túnel), baixar configuração (uma vez), revogar, aplicar com validação, restaurar versão, logs do serviço e de bloqueios, auditoria.
- Recursos: Debian (servidor wg0, UDP 51820, namespace sede); Ubuntu (par, namespace filial); rede lab como transporte.
- Testes: T-EXT-01 (permitido e bloqueado entre redes), T-EXT-02 (falha recusada, revogação, restauração) e experimento EXP-VPN (vazão, latência e perda com e sem VPN).
- Validação do professor: postado na Sala de Aula; aguardando validação.
