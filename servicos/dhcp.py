"""Adaptador DHCP (Kea DHCPv4): reservas, geracao da configuracao, aplicacao confirmada, concessoes e reconciliacao."""
import hashlib
import ipaddress
import json
import re
import time
from datetime import datetime, timedelta
from datetime import timezone as dt_tz

from django.db import transaction
from django.utils import timezone

from . import remoto
from .models import DhcpReserva, DhcpVersao, Tarefa

IFACE = 'enp0s8'
REDE = ipaddress.IPv4Network('192.168.100.0/24')
POOL = (ipaddress.IPv4Address('192.168.100.100'), ipaddress.IPv4Address('192.168.100.150'))
INFRA = {'192.168.100.10': 'Debian (servidor, IP estático)'}
DNS = '192.168.100.10'
DOMINIO = 'empresa.test'
TEMPOS = {'valid-lifetime': 3600, 'renew-timer': 900, 'rebind-timer': 1800}
CAMPOS = ('mac', 'ip', 'hostname', 'descricao')
ROTULO = re.compile(r'^(?!-)[a-z0-9-]{1,63}(?<!-)$')
LIMITE_EXECUCAO = 120


class ErroValidacao(Exception):
    pass


class Ocupado(Exception):
    pass


def normalizar(d):
    hexs = re.sub(r'[:\-.]', '', (d.get('mac') or '').strip().lower())
    if not re.fullmatch(r'[0-9a-f]{12}', hexs):
        raise ErroValidacao('MAC inválido (formato 08:00:27:37:62:d4).')
    if int(hexs[:2], 16) & 1 or hexs in ('0' * 12, 'f' * 12):
        raise ErroValidacao('MAC multicast, broadcast ou nulo não pode ser reservado.')
    mac = ':'.join(hexs[i:i + 2] for i in range(0, 12, 2))
    try:
        ip = ipaddress.IPv4Address((d.get('ip') or '').strip())
    except ValueError:
        raise ErroValidacao('Endereço IPv4 inválido.')
    if ip not in REDE or ip in (REDE.network_address, REDE.broadcast_address):
        raise ErroValidacao('O IP deve pertencer à sub-rede 192.168.100.0/24 (exceto rede e broadcast).')
    if str(ip) in INFRA:
        raise ErroValidacao(f'IP de infraestrutura: {INFRA[str(ip)]}.')
    if POOL[0] <= ip <= POOL[1]:
        raise ErroValidacao('IP dentro da faixa dinâmica 192.168.100.100–150; reserve fora da faixa.')
    hostname = (d.get('hostname') or '').strip().lower()
    if hostname and not ROTULO.match(hostname):
        raise ErroValidacao('Hostname inválido: letras minúsculas, dígitos e hífen.')
    return {'mac': mac, 'ip': str(ip), 'hostname': hostname, 'descricao': (d.get('descricao') or '').strip()[:120]}


def verificar(lista):
    macs, ips = set(), set()
    for r in lista:
        if r['mac'] in macs:
            raise ErroValidacao(f'MAC {r["mac"]} já possui reserva.')
        if r['ip'] in ips:
            raise ErroValidacao(f'IP {r["ip"]} já está reservado.')
        macs.add(r['mac'])
        ips.add(r['ip'])


def reservas():
    return [{'id': r.id, **{c: getattr(r, c) for c in CAMPOS}} for r in DhcpReserva.objects.all()]


def _limpa(lista):
    return [{c: r.get(c, '') for c in CAMPOS} for r in lista]


def gerar(lista):
    res = []
    for r in sorted(lista, key=lambda r: ipaddress.IPv4Address(r['ip'])):
        item = {'hw-address': r['mac'], 'ip-address': r['ip']}
        if r.get('hostname'):
            item['hostname'] = r['hostname']
        res.append(item)
    conf = {'Dhcp4': {
        'interfaces-config': {'interfaces': [IFACE], 'dhcp-socket-type': 'raw'},
        'lease-database': {'type': 'memfile', 'persist': True, 'name': '/var/lib/kea/kea-leases4.csv', 'lfc-interval': 3600},
        **TEMPOS,
        'authoritative': True,
        'subnet4': [{
            'id': 1, 'subnet': str(REDE),
            'pools': [{'pool': f'{POOL[0]} - {POOL[1]}'}],
            'option-data': [{'name': 'domain-name-servers', 'data': DNS},
                            {'name': 'domain-name', 'data': DOMINIO},
                            {'name': 'domain-search', 'data': DOMINIO}],
            'reservations': res}],
        'loggers': [{'name': 'kea-dhcp4', 'output-options': [{'output': 'stdout'}], 'severity': 'INFO'}]}}
    return json.dumps(conf, indent=2, ensure_ascii=True) + '\n'


def sha(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def _fim(t, estado, resultado, t0=None):
    t.estado, t.resultado, t.finalizada = estado, (resultado or '')[-4000:], timezone.now()
    if t0 is not None:
        t.duracao_ms = int((time.monotonic() - t0) * 1000)
    t.save()


def _confirmar(v):
    with transaction.atomic():
        DhcpReserva.objects.all().delete()
        DhcpReserva.objects.bulk_create([DhcpReserva(**r) for r in v.reservas])
        v.situacao = 'aplicada'
        v.save(update_fields=['situacao'])


def aplicar(usuario, nova, origem, chave):
    """Valida, versiona, aplica e so confirma com o Kea ativo na configuracao nova. Retorna (tarefa, executou)."""
    existente = Tarefa.objects.filter(chave=chave).first()
    if existente:
        return existente, False
    nova = _limpa(nova)
    verificar(nova)
    reconciliar()
    with transaction.atomic():
        if Tarefa.objects.filter(recurso='dhcp', estado__in=('solicitada', 'execucao', 'desconhecido')).exists():
            raise Ocupado()
        tarefa = Tarefa.objects.create(chave=chave, recurso='dhcp', acao=origem[:60], usuario=usuario,
                                       parametros={'origem': origem})
    numero = (DhcpVersao.objects.order_by('-numero').values_list('numero', flat=True).first() or 0) + 1
    conteudo = gerar(nova)
    hs = sha(conteudo)
    versao = DhcpVersao.objects.create(numero=numero, conteudo=conteudo, sha256=hs, reservas=nova,
                                       origem=origem[:120], usuario=usuario, tarefa=tarefa)
    tarefa.estado, tarefa.iniciada = 'execucao', timezone.now()
    tarefa.save(update_fields=['estado', 'iniciada'])
    t0 = time.monotonic()
    try:
        rc, out, err = remoto.executar('dhcp', ['aplicar', hs], entrada=conteudo, timeout=40)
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
        rc, out, err = remoto.executar('dhcp', ['estado'], timeout=8)
    except (remoto.TimeoutRemoto, remoto.ErroConexao):
        return {'ativo': 'desconhecido', 'porta67': None, 'sha256': None, 'erro': 'Sem comunicação com o servidor'}
    d = dict(l.split('=', 1) for l in out.splitlines() if '=' in l)
    p = d.get('porta67', '').strip()
    return {'ativo': d.get('ativo', '').strip() or 'desconhecido', 'porta67': int(p) if p.isdigit() else None,
            'sha256': d.get('sha256', '').strip() or None}


def reconciliar():
    limite = timezone.now() - timedelta(seconds=LIMITE_EXECUCAO)
    Tarefa.objects.filter(recurso='dhcp', estado__in=('solicitada', 'execucao'), criada__lt=limite).update(
        estado='desconhecido', resultado='Execução interrompida sem retorno; reconciliação necessária.')
    pendentes = list(Tarefa.objects.filter(recurso='dhcp', estado='desconhecido'))
    if not pendentes:
        return 0
    e = estado()
    if e['ativo'] == 'desconhecido':
        return 0
    for t in pendentes:
        v = DhcpVersao.objects.filter(tarefa=t).first()
        if v is None:
            _fim(t, 'falha', t.resultado + '\nNenhuma versão gerada; nada foi aplicado.')
        elif e['sha256'] == v.sha256 and e['ativo'] == 'active':
            _confirmar(v)
            _fim(t, 'concluida', t.resultado + '\nConfirmado na reconciliação (configuração instalada e serviço ativo).')
        else:
            v.situacao, v.motivo = 'falha', 'Reconciliação: configuração instalada difere da versão solicitada.'
            v.save(update_fields=['situacao', 'motivo'])
            _fim(t, 'falha', t.resultado + '\n' + v.motivo)
    return len(pendentes)


def interpretar_concessoes(texto, reservas_por_mac=None, agora=None):
    """Le o memfile do Kea (CSV, a ultima linha de cada endereco prevalece)."""
    agora = agora or time.time()
    reservas_por_mac = reservas_por_mac or {}
    ultimo, cab = {}, None
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith('address,'):
            cab = linha.split(',')
            continue
        if cab and linha:
            d = dict(zip(cab, linha.split(',')))
            if d.get('address'):
                ultimo[d['address']] = d
    lista = []
    for ip, d in ultimo.items():
        try:
            vl, exp, st = int(d.get('valid_lifetime') or 0), int(d.get('expire') or 0), int(d.get('state') or 0)
        except ValueError:
            continue
        if vl == 0:
            situacao = 'liberada'
        elif st == 1:
            situacao = 'recusada pelo cliente'
        elif st == 2 or exp <= agora:
            situacao = 'expirada'
        else:
            situacao = 'ativa'
        mac = (d.get('hwaddr') or '').lower()
        lista.append({'ip': ip, 'mac': mac, 'hostname': (d.get('hostname') or '').replace('&#x2c', ','),
                      'inicio': datetime.fromtimestamp(exp - vl, tz=dt_tz.utc) if exp and vl else None,
                      'expira': datetime.fromtimestamp(exp, tz=dt_tz.utc) if exp else None,
                      'situacao': situacao, 'reservada': reservas_por_mac.get(mac) == ip})
    lista.sort(key=lambda c: ipaddress.IPv4Address(c['ip']))
    return lista


def concessoes():
    rc, out, err = remoto.executar('dhcp', ['concessoes'], timeout=10)
    return interpretar_concessoes(out, {r.mac: r.ip for r in DhcpReserva.objects.all()})


def conflito_concessao(novo, lista):
    for c in lista:
        if c['situacao'] == 'ativa' and c['ip'] == novo['ip'] and c['mac'] != novo['mac']:
            return f'IP {novo["ip"]} está em uma concessão ativa de outro cliente ({c["mac"]}).'
    return None


def logs(n=200):
    rc, out, err = remoto.executar('dhcp', ['logs', str(n)], timeout=10)
    return out.splitlines()
