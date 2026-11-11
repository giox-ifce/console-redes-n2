import socket, subprocess, time
from collections import deque
import psutil

SERVICOS = [
    ('Apache', 'apache2', 80),
    ('vsftpd (FTP)', 'vsftpd', 21),
    ('Postfix (SMTP)', 'postfix', 25),
    ('Dovecot (IMAP)', 'dovecot', 143),
    ('OpenSSH', 'ssh', 22),
]
historico = deque(maxlen=180)
psutil.cpu_percent(None)

def estado_servico(unidade):
    try:
        r = subprocess.run(['systemctl', 'show', unidade, '-p', 'LoadState', '-p', 'ActiveState'],
                           capture_output=True, text=True, timeout=5)
        d = dict(l.split('=', 1) for l in r.stdout.splitlines() if '=' in l)
    except (subprocess.TimeoutExpired, OSError):
        return 'desconhecido'
    if r.returncode != 0 or d.get('LoadState') != 'loaded':
        return 'desconhecido'
    return {'active': 'ativo', 'inactive': 'inativo', 'failed': 'falha'}.get(d.get('ActiveState'), 'desconhecido')

def coletar():
    mem = psutil.virtual_memory()
    disco = psutil.disk_usage('/')
    a = {
        'ts': time.time(), 'host': socket.gethostname(),
        'cpu': psutil.cpu_percent(None), 'mem_pct': mem.percent,
        'mem_usada_mb': round((mem.total - mem.available) / 1048576),
        'mem_total_mb': round(mem.total / 1048576),
        'disco_pct': disco.percent,
        'disco_usado_gb': round(disco.used / 1e9, 1),
        'disco_total_gb': round(disco.total / 1e9, 1),
        'uptime_s': int(time.time() - psutil.boot_time()),
    }
    historico.append({'ts': a['ts'], 'cpu': a['cpu'], 'mem': a['mem_pct']})
    return a
