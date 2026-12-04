"""Camada de comunicacao: SSH (paramiko, host verificado) + sudo restrito a scripts fixos."""
import shlex
import socket

import paramiko
from django.conf import settings

SCRIPTS = {'dns': '/usr/local/sbin/console-dns', 'dhcp': '/usr/local/sbin/console-dhcp', 'vpn': '/usr/local/sbin/console-vpn', 'servico': '/usr/local/sbin/console-servico'}


class TimeoutRemoto(Exception):
    """A execucao pode ter ocorrido: resultado desconhecido, exige reconciliacao."""


class ErroConexao(Exception):
    """Nao conectou: nada foi executado."""


def executar(script, args, entrada=None, timeout=30):
    cmd = 'sudo -n ' + shlex.join([SCRIPTS[script], *[str(a) for a in args]])
    cli = paramiko.SSHClient()
    cli.load_host_keys(settings.SSH_KNOWN_HOSTS)
    cli.set_missing_host_key_policy(paramiko.RejectPolicy())
    try:
        cli.connect(settings.SSH_HOST, username=settings.SSH_USER, key_filename=settings.SSH_KEY,
                    timeout=5, banner_timeout=5, auth_timeout=5, look_for_keys=False, allow_agent=False)
    except (OSError, paramiko.SSHException) as e:
        cli.close()
        raise ErroConexao(type(e).__name__)
    try:
        stdin, stdout, stderr = cli.exec_command(cmd, timeout=timeout)
        if entrada is not None:
            stdin.write(entrada)
        stdin.channel.shutdown_write()
        out = stdout.read().decode('utf-8', 'replace')
        err = stderr.read().decode('utf-8', 'replace')
        return stdout.channel.recv_exit_status(), out, err
    except (socket.timeout, TimeoutError):
        raise TimeoutRemoto()
    finally:
        cli.close()
