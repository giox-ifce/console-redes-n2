# Módulo VPN entre redes – serviço exclusivo (Incremento 4, opção 3)

## Problema e utilidade empresarial
Uma empresa com sede e filial precisa que a rede da filial alcance os serviços internos da sede por um canal cifrado, sem expor esses serviços e sem dar à filial acesso às demais redes (laboratório e administração). O console provisiona e revoga o acesso de cada filial, aplica a política entre as redes e registra tudo.

## Topologia
| Rede | Endereço | Onde |
|---|---|---|
| Sede (serviços internos) | 172.16.10.0/24; host 172.16.10.10 com site interno | Debian, namespace sede (veth-sede 172.16.10.1) |
| Filial | 192.168.200.0/24; host 192.168.200.10 | Ubuntu, namespace filial (veth-filial 192.168.200.1) |
| Túnel WireGuard wg0 | 10.10.10.0/24 (Debian .1, filial .2), UDP 51820, MTU 1420 | Debian e Ubuntu |
| Transporte (underlay) | 192.168.100.0/24 (rede lab) | endpoint 192.168.100.10:51820 |
As redes da sede e da filial são namespaces de rede (redes isoladas no próprio kernel), criados pelos serviços vpn-redes (Debian) e vpn-filial (Ubuntu).

## Política entre redes
- WireGuard (criptográfica): no servidor, AllowedIPs do par = IP do túnel /32 + redes anunciadas; no cliente, AllowedIPs = túnel + rede da sede.
- nftables (table inet vpn, chain forward, policy drop): só aceita wg0 -> veth-sede de origens no conjunto redes_remotas (túnel + redes dos pares) para 172.16.10.0/24, e o retorno. O resto é descartado e registrado com o prefixo "vpn-bloqueado" (limite de 10 por segundo).
- O executor recusa pares que anunciem redes protegidas (192.168.100.0/24, 192.168.56.0/24, 172.16.10.0/24, 10.0.2.0/24), sobreposições, chaves duplicadas e IP do túnel reservado.

## Requisitos e rastreabilidade
| ID | Requisito | Componente | Teste | Evidência | Situação |
|---|---|---|---|---|---|
| RF-VPN-01 | Listar pares e estado (último handshake, tráfego) | console-vpn estado (wg show dump), aba Resumo e Pares | T-EXT-01 | evidencias/T-EXT-01.txt | Concluído |
| RF-VPN-02 | Criar par: chaves geradas e IP do túnel atribuído | vpn.gerar_chaves, vpn.proximo_ip, views_vpn | T-EXT-01 | T-EXT-01.txt | Concluído |
| RF-VPN-03 | Revogar par | vpn_revogar | T-EXT-02 | evidencias/T-EXT-02.txt | Concluído |
| RF-VPN-04 | Aplicar com validação e restaurar versão anterior | console-vpn aplicar (política + wg-quick strip + wg syncconf + conferência), VpnVersao | T-EXT-02 | T-EXT-02.txt | Concluído |
| RF-VPN-05 | Política entre sub-redes (AllowedIPs + nftables) | politica-vpn.nft, sincronizar() | T-EXT-01 | T-EXT-01.txt | Concluído |
| RF-VPN-06 | Logs e auditoria | aba Logs (serviço e bloqueios), AuditoriaEvento | T-EXT-01 | aba Logs | Concluído |
| RNF-VPN-01 | Chaves privadas fora do Git, dos logs e do banco em claro | servidor.key 600 root; chave do par cifrada (Fernet) até o download único | tests_vpn | tests_vpn.py | Concluído |
| RNF-VPN-02 | Experimento: hipótese, carga, métricas, comparação e limites | infra/experimento/vpn_experimento.py | EXP-VPN | evidencias/EXP-VPN.md | Concluído |

## Chaves
- Servidor: /etc/wireguard/servidor.key (root, 600); o console só vê a chave pública; a configuração exibida oculta a PrivateKey.
- Par: gerado no console (X25519), cifrado com Fernet (chave em ~/.lab_chave, fora do Git) até o download único; depois o campo é apagado. O arquivo baixado é instalado com permissão 600 e a cópia de Downloads é destruída (shred). Repetir o download é recusado e auditado; perdeu o arquivo, revoga-se e cria-se outro par.

## Fluxo de alteração
Validação no console, Tarefa idempotente, VpnVersao com o bloco [Peer] e SHA-256, SSH (consolessh) com sudo -n /usr/local/sbin/console-vpn aplicar <sha256>, conferência de integridade e da política, wg-quick strip, backup, wg syncconf (sem derrubar o túnel), rotas e conjunto nftables sincronizados, confirmação pelo wg show (pares instalados = pares esperados). Recusa: código 3, nada aplicado. Falha na confirmação: restaura a anterior (código 4). Timeout: resultado desconhecido, reconciliado pelo SHA-256 instalado.

## Experimento de desempenho (evidencias/EXP-VPN.md)
Hipótese: o encapsulamento do WireGuard (cerca de 60 bytes, MTU 1420) e a cifra em software reduziriam a vazão TCP em 5 a 25%, acrescentariam décimos de milissegundo de latência e manteriam a perda perto de zero.
Carga controlada: Ubuntu (cliente) para Debian (servidor), 3 repetições; iperf3 TCP 10 s nos dois sentidos, UDP a 300 Mbit/s por 10 s, 50 pings a cada 0,2 s; caminho direto (192.168.100.10) e túnel (10.10.10.1).
Resultados (média e desvio): TCP Ubuntu->Debian 467,2 ± 160,5 contra 20,8 ± 4,8 Mbit/s (-95,5%); TCP Debian->Ubuntu 448,7 ± 128,2 contra 48,1 ± 0,1 Mbit/s (-89,3%); UDP entregue 22,6 ± 14,7 contra 31,2 ± 2,6 Mbit/s; perda UDP 4,3% contra 0,1%; jitter 0,5 contra 0,4 ms; RTT médio 1,76 contra 3,10 ms (+76%); RTT máximo 4,29 contra 9,74 ms; perda no ping 0% nos dois casos.
Comparação: a hipótese de vazão foi refutada; a queda foi de cerca de 90%. A latência aumentou mais que o previsto, mas segue baixa para uso interativo, e não houve perda.
Limites observados: mesmo sem VPN, o UDP entregou só cerca de 22 Mbit/s dos 300 ofertados, o que indica um teto de cerca de 2 mil pacotes por segundo da placa emulada do VirtualBox (Intel PRO/1000) para tráfego sem agrupamento. O TCP direto escapa desse teto porque a placa agrupa segmentos (segmentation offload); o WireGuard encapsula tudo em UDP de 1420 bytes e cai no mesmo teto (cerca de 1,8 mil pacotes × 1420 bytes ≈ 20 Mbit/s). O gargalo observado é a taxa de pacotes da placa emulada, e não a criptografia. Melhoria a testar: placa virtio-net nas VMs. A alta variação do TCP direto (± 160 Mbit/s) vem da disputa de CPU no mesmo host. O resultado vale para este ambiente de VMs num único host e não para enlaces físicos.

## Testes
- Automatizados: manage.py test servicos.tests_vpn (chaves, validação, bloco, criar/baixar uma vez/revogar, recusa sem criar par, leitor e outro usuário negados).
- T-EXT-01: par "filial" criado pelo console; filial e Ubuntu alcançam a sede (0% de perda, site respondendo); tentativa de alcançar 192.168.56.0/24 pelo túnel teve 100% de perda e foi registrada (vpn-bloqueado).
- T-EXT-02: bloco com rede protegida recusado pelo executor (código 3) com a configuração válida preservada; revogação derruba o acesso da filial (100% de perda); restauração da versão anterior devolve o acesso (0% de perda).

## Comandos de conferência (seção 12.3)
sudo wg show wg0 · systemctl is-active wg-quick@wg0 vpn-redes vpn-sede-web · sudo nft list table inet vpn · sudo journalctl -k -g vpn-bloqueado · no Ubuntu: sudo ip netns exec filial curl http://172.16.10.10/

## Limitações
Um par de teste (filial); sede e filial simuladas por namespaces na mesma infraestrutura; validação do professor ainda pendente no registro.
