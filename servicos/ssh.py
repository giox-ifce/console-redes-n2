import re, shlex
import paramiko
from django.conf import settings

NOME = re.compile(r'^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$')
SCRIPT = '/usr/local/sbin/console-hostname'
LOGS = {
    'apache2': lambda n: ['tail', '-n', str(n), '/var/log/apache2/access.log'],
    'vsftpd': lambda n: ['journalctl', '-u', 'vsftpd', '-n', str(n), '--no-pager'],
    'postfix': lambda n: ['journalctl', '-u', 'postfix', '-n', str(n), '--no-pager'],
    'dovecot': lambda n: ['journalctl', '-u', 'dovecot', '-n', str(n), '--no-pager'],
    'ssh': lambda n: ['journalctl', '-u', 'ssh', '-n', str(n), '--no-pager'],
}

def executar(argv, timeout=10):
    c = paramiko.SSHClient()
    c.load_host_keys(settings.SSH_KNOWN_HOSTS)
    c.set_missing_host_key_policy(paramiko.RejectPolicy())
    c.connect(settings.SSH_HOST, port=22, username=settings.SSH_USER,
              key_filename=settings.SSH_KEY, timeout=timeout, banner_timeout=timeout,
              auth_timeout=timeout, look_for_keys=False, allow_agent=False)
    try:
        _, out, err = c.exec_command(shlex.join(argv), timeout=timeout)
        o = out.read().decode('utf-8', 'replace')
        rc = out.channel.recv_exit_status()
        return rc, o, err.read().decode('utf-8', 'replace')
    finally:
        c.close()

def hostname():
    return executar(['hostnamectl', '--static'])[1].strip()

def info():
    return {'usuario': executar(['whoami'])[1].strip(), 'hostname': hostname(),
            'kernel': executar(['uname', '-sr'])[1].strip()}

def definir_hostname(nome):
    if not NOME.match(nome):
        return False
    rc, _, _ = executar(['sudo', '-n', SCRIPT, nome])
    return rc == 0 and hostname() == nome
