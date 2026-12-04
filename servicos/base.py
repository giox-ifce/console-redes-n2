"""Servicos da base (Parte 1): estado, ciclo de vida, configuracoes basicas validadas e fila do Postfix.
Canal padrao: SSH (consolessh). Operacoes sobre o proprio SSH usam o canal local (sudo restrito), independente do SSH."""
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import remoto
from .models import ConfigVersao, Tarefa

SCRIPT = '/usr/local/sbin/console-servico'
SERVICOS = {'apache2': ('Apache – site e console', 80), 'vsftpd': ('FTP – vsftpd', 21), 'postfix': ('SMTP – Postfix', 25),
            'dovecot': ('IMAP – Dovecot', 143), 'ssh': ('SSH – OpenSSH', 22)}
PARAMETROS = {
    'vsftpd_max_clients': ('vsftpd', 'FTP: conexões simultâneas (max_clients)', 1, 200, 'conexões'),
    'postfix_message_size_limit': ('postfix', 'SMTP: tamanho máximo da mensagem (message_size_limit)', 1048576, 52428800, 'bytes'),
    'dovecot_imap_conexoes': ('dovecot', 'IMAP: conexões por usuário e IP (mail_max_userip_connections)', 1, 50, 'conexões'),
    'ssh_max_auth_tries': ('ssh', 'SSH: tentativas de autenticação (MaxAuthTries)', 1, 10, 'tentativas'),
}
OPERACOES = ('start', 'stop', 'restart')
SITUACAO = {'active': 'ativo', 'inactive': 'inativo', 'failed': 'falha', 'activating': 'iniciando', 'deactivating': 'parando', 'reloading': 'recarregando'}


class ErroValidacao(Exception):
    pass


def _local(args, timeout):
    try:
        r = subprocess.run(['sudo', '-n', SCRIPT, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise remoto.TimeoutRemoto()
    return r.returncode, r.stdout, r.stderr


def executar(args, timeout=30):
    if 'ssh' in args or 'ssh_max_auth_tries' in args:
        return ('local',) + _local(args, timeout)
    try:
        return ('ssh',) + remoto.executar('servico', args, timeout=timeout)
    except remoto.ErroConexao:
        return ('local (SSH indisponível)',) + _local(args, timeout)


def kv(out):
    return dict(l.split('=', 1) for l in out.splitlines() if '=' in l)


def estado(unidade):
    try:
        canal, rc, out, err = executar(['estado', unidade], timeout=10)
    except remoto.TimeoutRemoto:
        return {'situacao': 'desconhecido', 'canal': '-', 'saude': '?'}
    d = kv(out)
    return {'situacao': SITUACAO.get(d.get('ativo', ''), 'desconhecido'), 'sub': d.get('sub', ''), 'desde': d.get('desde', ''),
            'saude': d.get('saude', '?'), 'religamento': d.get('religamento_armado', ''), 'canal': canal}


def todos():
    with ThreadPoolExecutor(max_workers=6) as ex:
        estados = dict(zip(SERVICOS, ex.map(estado, SERVICOS)))
        f = ex.submit(fila).result()
    return estados, f


def fila():
    try:
        canal, rc, out, err = executar(['fila'], timeout=10)
    except remoto.TimeoutRemoto:
        return None
    d = kv(out)
    return {'mensagens': int(d['mensagens']) if d.get('mensagens', '').isdigit() else None,
            'resumo': ' '.join(l for l in out.splitlines() if '=' not in l)}


def _fim(t, estado_, resultado, t0):
    t.estado, t.resultado, t.finalizada = estado_, resultado[-4000:], timezone.now()
    t.duracao_ms = int((time.monotonic() - t0) * 1000)
    t.save()
    return t


def acao(usuario, unidade, op, chave):
    existente = Tarefa.objects.filter(chave=chave).first()
    if existente:
        return existente, False
    if unidade not in SERVICOS or op not in OPERACOES:
        raise ErroValidacao('Serviço ou operação não permitidos.')
    if unidade == 'apache2' and op == 'stop':
        raise ErroValidacao('O Apache publica o próprio console: parar pelo painel não é permitido (contingência: console da VM).')
    recurso = 'base:' + unidade
    with transaction.atomic():
        if Tarefa.objects.filter(recurso=recurso, estado='execucao', criada__gte=timezone.now() - timedelta(seconds=120)).exists():
            raise ErroValidacao('Há outra operação em andamento neste serviço.')
        t = Tarefa.objects.create(chave=chave, recurso=recurso, acao=op, usuario=usuario, estado='execucao',
                                  iniciada=timezone.now(), parametros={'unidade': unidade})
    t0 = time.monotonic()
    try:
        canal, rc, out, err = executar(['acao', unidade, op], timeout=60)
    except remoto.TimeoutRemoto:
        return _fim(t, 'desconhecido', 'Tempo esgotado: a operação pode ter ocorrido; consulte o estado antes de repetir.', t0), True
    d = kv(out)
    ok = rc == 0 and d.get('ativo') == ('inactive' if op == 'stop' else 'active') and (op == 'stop' or d.get('saude') == 'ok')
    extra = ' '.join(l for l in out.splitlines() if '=' not in l)
    texto = f'canal {canal}; estado após a operação: {d.get("ativo")}; saúde da porta: {d.get("saude")}. {extra} {err.strip()[-200:]}'
    return _fim(t, 'concluida' if ok else 'falha', texto.strip(), t0), True


def config_ler(parametro):
    try:
        canal, rc, out, err = executar(['cfg-ler', parametro], timeout=15)
    except remoto.TimeoutRemoto:
        return None
    v = kv(out).get('valor', '').strip()
    return int(v) if v.isdigit() else None


def config_aplicar(usuario, parametro, valor_txt, origem='alterar'):
    if parametro not in PARAMETROS:
        raise ErroValidacao('Parâmetro inexistente.')
    serv, rotulo, mn, mx, un = PARAMETROS[parametro]
    if not str(valor_txt).strip().isdigit():
        raise ErroValidacao('Informe um número inteiro.')
    valor = int(valor_txt)
    if not mn <= valor <= mx:
        raise ErroValidacao(f'Valor fora da faixa permitida ({mn} a {mx} {un}).')
    anterior = config_ler(parametro)
    try:
        canal, rc, out, err = executar(['cfg-aplicar', parametro, str(valor)], timeout=60)
    except remoto.TimeoutRemoto:
        return ConfigVersao.objects.create(parametro=parametro, valor=valor, anterior=anterior, situacao='desconhecida',
                                           motivo='Tempo esgotado; confira o valor atual antes de repetir.', origem=origem, usuario=usuario)
    if rc == 0 and f'OK valor={valor}' in out:
        situacao, motivo = 'aplicada', f'validado, recarregado e confirmado (canal {canal})'
        if serv == 'ssh':
            try:
                remoto.executar('servico', ['estado', 'ssh'], timeout=10)
                motivo += '; nova conexão SSH confirmada'
            except (remoto.ErroConexao, remoto.TimeoutRemoto):
                motivo += '; ATENÇÃO: nova conexão SSH não confirmada'
    else:
        situacao, motivo = ('recusada' if rc == 3 else 'falha'), (out + err).strip()[-300:]
    return ConfigVersao.objects.create(parametro=parametro, valor=valor, anterior=anterior, situacao=situacao,
                                       motivo=motivo, origem=origem, usuario=usuario)


def logs(unidade, n=200):
    canal, rc, out, err = executar(['logs', unidade, str(n)], timeout=15)
    return out.splitlines()
