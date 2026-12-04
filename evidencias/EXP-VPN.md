# Experimento de desempenho da VPN (WireGuard) - 2026-12-03T22:37:06 a 2026-12-03T22:41:20

Cliente Ubuntu e servidor Debian (VMs de 2 vCPU/4 GiB no mesmo host, VirtualBox 7.2.16, rede interna). MTU wg0 1420. 3 repeticoes; iperf3 10 s por medida; UDP a 300 Mbit/s; ping 50 pacotes a cada 0,2 s.

| Metrica | Sem VPN | Com VPN | Variacao |
|---|---|---|---|
| TCP Ubuntu->Debian | 467.2 +- 160.5 Mbit/s | 20.8 +- 4.8 Mbit/s | -95.5% |
| TCP Debian->Ubuntu | 448.7 +- 128.2 Mbit/s | 48.1 +- 0.1 Mbit/s | -89.3% |
| UDP entregue (300 ofertados) | 22.6 +- 14.7 Mbit/s | 31.2 +- 2.6 Mbit/s | +38.1% |
| UDP perda | 4.3 +- 6.8 % | 0.1 +- 0.2 % | -98.0% |
| UDP jitter | 0.5 +- 0.2 ms | 0.4 +- 0.3 ms | -6.4% |
| RTT medio | 1.762 | 3.098 | +75.8% |
| RTT maximo | 4.290 | 9.743 | +127.1% |
| Perda no ping | 0.000 | 0.000 | +0.0% |
