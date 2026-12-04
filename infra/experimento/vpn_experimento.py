"""Experimento VPN: vazao (iperf3 TCP/UDP), latencia e perda (ping) com e sem o tunel WireGuard.
Cliente: Ubuntu (via ssh ubuntu). Servidor: Debian (iperf3 -s). Gera evidencias/EXP-VPN.md e .json."""
import json, re, statistics as st, subprocess, time
from datetime import datetime
ALVOS = [('sem VPN (rede lab)', '192.168.100.10'), ('com VPN (tunel wg0)', '10.10.10.1')]
REPS = 3


def ssh(cmd, timeout=60):
    r = subprocess.run(['ssh', '-o', 'BatchMode=yes', 'ubuntu', cmd], capture_output=True, text=True, timeout=timeout)
    return r.stdout


def iperf(ip, extra):
    return json.loads(ssh(f'iperf3 -c {ip} -t 10 -J {extra}'))


def ping(ip):
    out = ssh(f'ping -c 50 -i 0.2 -q {ip}')
    perda = float(re.search(r'([\d.]+)% packet loss', out).group(1))
    mn, md, mx, dv = map(float, re.search(r'= ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+) ms', out).groups())
    return {'perda_pct': perda, 'rtt_min': mn, 'rtt_med': md, 'rtt_max': mx, 'rtt_desvio': dv}


srv = subprocess.Popen(['iperf3', '-s'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
res = {'inicio': datetime.now().isoformat(timespec='seconds'), 'repeticoes': REPS,
       'mtu_wg0': open('/sys/class/net/wg0/mtu').read().strip(), 'alvos': {}}
try:
    for nome, ip in ALVOS:
        d = {'tcp_envio': [], 'tcp_recebe': [], 'udp_mbps': [], 'udp_perda': [], 'udp_jitter': []}
        for i in range(REPS):
            print(f'{nome}: repeticao {i + 1}/{REPS}', flush=True)
            a = iperf(ip, '')
            d['tcp_envio'].append(a['end']['sum_received']['bits_per_second'] / 1e6)
            time.sleep(1)
            b = iperf(ip, '-R')
            d['tcp_recebe'].append(b['end']['sum_received']['bits_per_second'] / 1e6)
            time.sleep(1)
            s = iperf(ip, '-u -b 300M')['end']['sum']
            d['udp_mbps'].append(s['bits_per_second'] / 1e6)
            d['udp_perda'].append(s['lost_percent'])
            d['udp_jitter'].append(s['jitter_ms'])
            time.sleep(1)
        d['ping'] = ping(ip)
        res['alvos'][nome] = d
finally:
    srv.terminate()
res['fim'] = datetime.now().isoformat(timespec='seconds')
json.dump(res, open('evidencias/EXP-VPN.json', 'w'), indent=1)

m, dp = st.mean, (lambda v: st.stdev(v) if len(v) > 1 else 0.0)
s, c = res['alvos'][ALVOS[0][0]], res['alvos'][ALVOS[1][0]]
var = lambda a, b: (b - a) / a * 100 if a else 0.0
L = [f"# Experimento de desempenho da VPN (WireGuard) - {res['inicio']} a {res['fim']}", '',
     f"Cliente Ubuntu e servidor Debian (VMs de 2 vCPU/4 GiB no mesmo host, VirtualBox 7.2.16, rede interna). MTU wg0 {res['mtu_wg0']}. "
     f"{REPS} repeticoes; iperf3 10 s por medida; UDP a 300 Mbit/s; ping 50 pacotes a cada 0,2 s.", '',
     '| Metrica | Sem VPN | Com VPN | Variacao |', '|---|---|---|---|']
for rot, ch, un in (('TCP Ubuntu->Debian', 'tcp_envio', 'Mbit/s'), ('TCP Debian->Ubuntu', 'tcp_recebe', 'Mbit/s'),
                    ('UDP entregue (300 ofertados)', 'udp_mbps', 'Mbit/s'), ('UDP perda', 'udp_perda', '%'), ('UDP jitter', 'udp_jitter', 'ms')):
    L.append(f'| {rot} | {m(s[ch]):.1f} +- {dp(s[ch]):.1f} {un} | {m(c[ch]):.1f} +- {dp(c[ch]):.1f} {un} | {var(m(s[ch]), m(c[ch])):+.1f}% |')
for rot, ch in (('RTT medio', 'rtt_med'), ('RTT maximo', 'rtt_max'), ('Perda no ping', 'perda_pct')):
    L.append(f'| {rot} | {s["ping"][ch]:.3f} | {c["ping"][ch]:.3f} | {var(s["ping"][ch], c["ping"][ch]):+.1f}% |')
open('evidencias/EXP-VPN.md', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
