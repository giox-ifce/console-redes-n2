"""Adaptador VPN (WireGuard wg0): pares, chaves, aplicacao confirmada, versoes e reconciliacao."""
import base64
import hashlib
import ipaddress
import re
import time
from datetime import timedelta

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from django.db import transaction
from django.utils import timezone

from . import remoto
from .models import Tarefa, VpnPar, VpnVersao

TUNEL = ipaddress.ip_network('10.10.10.0/24')
SERVIDOR_TUNEL = ipaddress.ip_address('10.10.10.1')
ENDPOINT = '192.168.100.10:51820'
REDE_SEDE = '172.16.10.0/24'
PROIBIDAS = [ipaddress.ip_network(x) for x in ('192.168.100.0/24', '192.168.56.0/24', '172.16.10.0/24', '10.0.2.0/24')]
NOME = re.compile(r'^[a-z][a-z0-9-]{1,30}$')
KEEPALIVE = 25
LIMITE_EXECUCAO = 120


class ErroValidacao(Exception):
    pass


class Ocupado(Exception):
    pass


def gerar_chaves():
    k = X25519PrivateKey.generate()
    priv = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(priv).decode(), base64.b64encode(pub).decode()


def redes_de(texto):
    redes = []
    for x in [t.strip() for t in (texto or '').replace(';', ',').split(',') if t.strip()]:
        try:
            n = ipaddress.ip_network(x, strict=True)
        except ValueError:
            raise ErroValidacao(f'Rede inválida: {x[:40]} (use o CIDR exato, ex.: 192.168.200.0/24).')
        if n.version != 4 or not n.is_private:
            raise ErroValidacao(f'{n}: use uma rede IPv4 privada.')
        if n.overlaps(TUNEL):
            raise ErroValidacao(f'{n} sobrepõe a rede do túnel {TUNEL}.')
        if any(n.overlaps(p) for p in PROIBIDAS):
            raise ErroValidacao(f'{n} sobrepõe uma rede protegida (laboratório, host-only, sede ou NAT).')
        if n.prefixlen < 16:
            raise ErroValidacao(f'{n} é grande demais (mínimo /16).')
        redes.append(n)
    if len(redes) > 4:
        raise ErroValidacao('No máximo 4 redes por par.')
    return redes


def dic(p):
    return {'nome': p.nome, 'chave_publica': p.chave_publica, 'ip_tunel': p.ip_tunel, 'redes': p.redes, 'keepalive': p.keepalive}


def pares_ativos():
    return [dic(p) for p in VpnPar.objects.filter(ativo=True)]


def normalizar(dados):
    nome = (dados.get('nome') or '').strip().lower()
    if not NOME.match(nome):
        raise ErroValidacao('Nome inválido: comece com letra; use minúsculas, dígitos e hífen (2 a 31).')
    return nome, ', '.join(str(n) for n in redes_de(dados.get('redes')))


def verificar(pares):
    nomes, chaves, ips, redes = set(), set(), set(), []
    for p in pares:
        for valor, vistos, rotulo in ((p['nome'], nomes, 'Nome'), (p['chave_publica'], chaves, 'Chave pública'), (p['ip_tunel'], ips, 'IP do túnel')):
            if valor in vistos:
                raise ErroValidacao(f'{rotulo} duplicado: {valor}.')
            vistos.add(valor)
        for n in redes_de(p['redes']):
            if any(n.overlaps(o) for o in redes):
                raise ErroValidacao(f'A rede {n} já é anunciada por outro par.')
            redes.append(n)


def proximo_ip():
    usados = set(VpnPar.objects.values_list('ip_tunel', flat=True))
    for h in TUNEL.hosts():
        if h != SERVIDOR_TUNEL and str(h) not in usados:
            return str(h)
    raise ErroValidacao('Não há IP livre na rede do túnel.')


def gerar_bloco(pares):
    linhas = []
    for p in sorted(pares, key=lambda p: ipaddress.ip_address(p['ip_tunel'])):
        permitidos = ', '.join([f"{p['ip_tunel']}/32"] + [str(n) for n in redes_de(p['redes'])])
        linhas += [f"# {p['nome']}", '[Peer]', f"PublicKey = {p['chave_publica']}", f'AllowedIPs = {permitidos}',
                   f"PersistentKeepalive = {p['keepalive']}", '']
    return '\n'.join(linhas) + ('\n' if linhas else '')


def sha(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def _fim(t, estado, resultado, t0=None):
    t.estado, t.resultado, t.finalizada = estado, (resultado or '')[-4000:], timezone.now()
    if t0 is not None:
        t.duracao_ms = int((time.monotonic() - t0) * 1000)
    t.save()


def _confirmar(v):
    chaves = {p['chave_publica'] for p in v.pares}
    with transaction.atomic():
        VpnPar.objects.filter(chave_publica__in=chaves).update(ativo=True, revogado_em=None)
        for p in VpnPar.objects.filter(ativo=True).exclude(chave_publica__in=chaves):
            p.ativo, p.revogado_em, p.chave_privada_cifrada = False, timezone.now(), ''
            p.save(update_fields=['ativo', 'revogado_em', 'chave_privada_cifrada'])
        v.situacao = 'aplicada'
        v.save(update_fields=['situacao'])


def aplicar(usuario, pares, origem, chave):
    existente = Tarefa.objects.filter(chave=chave).first()
    if existente:
        return existente, False
    verificar(pares)
    reconciliar()
    with transaction.atomic():
        if Tarefa.objects.filter(recurso='vpn', estado__in=('solicitada', 'execucao', 'desconhecido')).exists():
            raise Ocupado()
        tarefa = Tarefa.objects.create(chave=chave, recurso='vpn', acao=origem[:60], usuario=usuario, parametros={'origem': origem})
    numero = (VpnVersao.objects.order_by('-numero').values_list('numero', flat=True).first() or 0) + 1
    conteudo = gerar_bloco(pares)
    hs = sha(conteudo)
    versao = VpnVersao.objects.create(numero=numero, conteudo=conteudo, sha256=hs, pares=pares, origem=origem[:120],
                                      usuario=usuario, tarefa=tarefa)
    tarefa.estado, tarefa.iniciada = 'execucao', timezone.now()
    tarefa.save(update_fields=['estado', 'iniciada'])
    t0 = time.monotonic()
    try:
        rc, out, err = remoto.executar('vpn', ['aplicar', hs], entrada=conteudo, timeout=40)
    except remoto.TimeoutRemoto:
        versao.situacao = 'desconhecida'
        versao.save(update_fields=['situacao'])
        _fim(tarefa, 'desconhecido', 'Tempo esgotado: a aplicação pode ter ocorrido. Reconciliação pendente.', t0)
        return tarefa, True
    except remoto.ErroConexao as e:
        versao.situacao, versao.motivo = 'falha', f'Sem conexão ({e}); nada aplicado.'
        versao.save(update_fields=['situacao', 'motivo'])
        _fim(tarefa, 'falha', versao.motivo, t0)
        return tarefa, True
    saida = (out + err).strip()
    if rc == 0 and f'OK sha256={hs}' in out:
        _confirmar(versao)
        _fim(tarefa, 'concluida', saida, t0)
    else:
        versao.situacao = 'recusada' if rc == 3 else 'falha'
        versao.motivo = saida[-500:]
        versao.save(update_fields=['situacao', 'motivo'])
        _fim(tarefa, 'falha', saida or f'código {rc}', t0)
    return tarefa, True


def estado():
    try:
        rc, out, err = remoto.executar('vpn', ['estado'], timeout=8)
    except (remoto.TimeoutRemoto, remoto.ErroConexao):
        return {'ativo': 'desconhecido', 'politica': None, 'chave_publica': None, 'porta': None, 'sha256': None,
                'pares': [], 'erro': 'Sem comunicação com o servidor'}
    d, pares = {}, []
    for l in out.splitlines():
        if l.startswith('par='):
            c = l[4:].split('|')
            if len(c) == 6:
                pares.append({'chave_publica': c[0], 'endpoint': None if c[1] == '(none)' else c[1], 'permitidos': c[2],
                              'handshake': int(c[3]) if c[3].isdigit() else 0,
                              'rx': int(c[4]) if c[4].isdigit() else 0, 'tx': int(c[5]) if c[5].isdigit() else 0})
        elif '=' in l:
            k, v = l.split('=', 1)
            d[k] = v.strip()
    return {'ativo': d.get('ativo') or 'desconhecido', 'politica': d.get('politica'), 'chave_publica': d.get('chave_publica'),
            'porta': d.get('porta'), 'sha256': d.get('sha256'), 'pares': pares}


def reconciliar():
    limite = timezone.now() - timedelta(seconds=LIMITE_EXECUCAO)
    Tarefa.objects.filter(recurso='vpn', estado__in=('solicitada', 'execucao'), criada__lt=limite).update(
        estado='desconhecido', resultado='Execução interrompida sem retorno; reconciliação necessária.')
    pendentes = list(Tarefa.objects.filter(recurso='vpn', estado='desconhecido'))
    if not pendentes:
        return 0
    e = estado()
    if e['ativo'] == 'desconhecido':
        return 0
    for t in pendentes:
        v = VpnVersao.objects.filter(tarefa=t).first()
        if v is None:
            _fim(t, 'falha', t.resultado + '\nNenhuma versão gerada; nada foi aplicado.')
        elif e['sha256'] == v.sha256 and e['ativo'] == 'active':
            _confirmar(v)
            _fim(t, 'concluida', t.resultado + '\nConfirmado na reconciliação (pares instalados e serviço ativo).')
        else:
            v.situacao, v.motivo = 'falha', 'Reconciliação: pares instalados diferem da versão solicitada.'
            v.save(update_fields=['situacao', 'motivo'])
            _fim(t, 'falha', t.resultado + '\n' + v.motivo)
    return len(pendentes)


def configuracao_cliente(par, privada, chave_servidor):
    return (f'# Configuracao WireGuard do par "{par.nome}" - gerada pelo console N2 em {timezone.localtime():%d/%m/%Y %H:%M}\n'
            f'# Instalar: sudo install -m 600 {par.nome}.conf /etc/wireguard/wg0.conf && sudo systemctl enable --now wg-quick@wg0\n'
            f'# Guarde este arquivo: a chave privada nao fica armazenada no console.\n'
            f'[Interface]\nPrivateKey = {privada}\nAddress = {par.ip_tunel}/24\n\n'
            f'[Peer]\n# servidor da sede (Debian)\nPublicKey = {chave_servidor}\nEndpoint = {ENDPOINT}\n'
            f'AllowedIPs = {TUNEL}, {REDE_SEDE}\nPersistentKeepalive = {KEEPALIVE}\n')


def ler():
    rc, out, err = remoto.executar('vpn', ['ler'], timeout=10)
    return out


def logs(tipo='servico', n=200):
    rc, out, err = remoto.executar('vpn', ['bloqueios' if tipo == 'bloqueios' else 'logs', str(n)], timeout=10)
    return [l for l in out.splitlines() if l.strip() and not l.startswith('-- No entries')]
