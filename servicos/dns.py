"""Adaptador DNS: validacao, geracao da zona, aplicacao confirmada, rollback e reconciliacao."""
import ipaddress
import re
import time
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import remoto
from .models import DnsRegistro, DnsVersao, Tarefa

ZONAS = {'direta': 'empresa.test', 'reversa': '100.168.192.in-addr.arpa'}
TIPOS = {'direta': ('A', 'CNAME', 'MX', 'TXT'), 'reversa': ('PTR',)}
TIPOS_CONSULTA = ('A', 'MX', 'CNAME', 'PTR', 'TXT', 'SOA', 'NS')
CAMPOS = ('nome', 'tipo', 'valor', 'prioridade', 'ttl', 'protegido')
ROTULO = re.compile(r'^(?!-)[a-z0-9-]{1,63}(?<!-)$')
SOA = '@ IN SOA ns1.empresa.test. admin.empresa.test. ( {serial} 3600 600 86400 300 )'
LIMITE_EXECUCAO = 120  # segundos em execucao sem retorno -> resultado desconhecido


class ErroValidacao(Exception):
    pass


class Ocupado(Exception):
    pass


def _nome_ok(n):
    return 0 < len(n) <= 253 and all(ROTULO.match(p) for p in n.split('.'))


def _destino(v):
    v = v.strip().lower()
    base = v.rstrip('.')
    if not _nome_ok(base):
        raise ErroValidacao('Destino inválido: use um nome como "correio" ou "host.exemplo.com.".')
    return v if v.endswith('.') else base + '.empresa.test.'


def normalizar(d):
    zona = d.get('zona') or ''
    if zona not in ZONAS:
        raise ErroValidacao('Zona inválida.')
    tipo = (d.get('tipo') or '').strip().upper()
    if tipo not in TIPOS[zona]:
        raise ErroValidacao(f'Tipo {tipo or "vazio"} não é permitido na zona {ZONAS[zona]}.')
    nome = (d.get('nome') or '').strip().lower().rstrip('.')
    if not nome:
        raise ErroValidacao('Informe o nome.')
    if zona == 'reversa':
        if not nome.isdigit() or not 1 <= int(nome) <= 254:
            raise ErroValidacao('Na zona reversa o nome é o último octeto do IP (1 a 254).')
        nome = str(int(nome))
    else:
        if nome == 'empresa.test':
            nome = '@'
        elif nome.endswith('.empresa.test'):
            nome = nome[:-len('.empresa.test')]
        if nome != '@' and not _nome_ok(nome):
            raise ErroValidacao('Nome inválido: use letras minúsculas, dígitos e hífen (ex.: intranet).')
    valor = (d.get('valor') or '').strip()
    prioridade = None
    if tipo == 'A':
        try:
            ip = ipaddress.IPv4Address(valor)
        except ValueError:
            raise ErroValidacao('O valor de um registro A deve ser um IPv4.')
        if not ip.is_private or ip.is_loopback or ip.is_unspecified:
            raise ErroValidacao('Use um IPv4 privado da rede do laboratório.')
        valor = str(ip)
    elif tipo in ('CNAME', 'MX', 'PTR'):
        valor = _destino(valor)
        if tipo == 'MX':
            try:
                prioridade = int(d.get('prioridade') or 10)
            except ValueError:
                raise ErroValidacao('Prioridade MX deve ser numérica.')
            if not 0 <= prioridade <= 65535:
                raise ErroValidacao('Prioridade MX fora da faixa 0–65535.')
    elif tipo == 'TXT':
        if not re.fullmatch(r'[ -~]{1,200}', valor) or '"' in valor or '\\' in valor:
            raise ErroValidacao('TXT: até 200 caracteres ASCII, sem aspas nem barra invertida.')
    ttl = d.get('ttl')
    if ttl in (None, ''):
        ttl = None
    else:
        try:
            ttl = int(ttl)
        except ValueError:
            raise ErroValidacao('TTL deve ser numérico.')
        if not 60 <= ttl <= 86400:
            raise ErroValidacao('TTL fora da faixa 60–86400 s.')
    if tipo == 'CNAME' and nome == '@':
        raise ErroValidacao('O nome da zona (@) não pode ser CNAME.')
    return {'zona': zona, 'nome': nome, 'tipo': tipo, 'valor': valor, 'prioridade': prioridade, 'ttl': ttl}


def verificar(lista):
    vistos, por_nome = set(), {}
    for r in lista:
        k = (r['nome'], r['tipo'], r['valor'])
        if k in vistos:
            raise ErroValidacao(f'Registro duplicado: {r["nome"]} {r["tipo"]} {r["valor"]}.')
        vistos.add(k)
        por_nome.setdefault(r['nome'], []).append(r['tipo'])
    for nome, tipos in por_nome.items():
        if 'CNAME' in tipos and len(tipos) > 1:
            raise ErroValidacao(f'"{nome}" teria CNAME junto com outros registros; CNAME deve ser exclusivo.')
        if tipos.count('PTR') > 1:
            raise ErroValidacao(f'O endereço .{nome} já possui PTR.')


def registros(zona):
    return [{'id': r.id, **{c: getattr(r, c) for c in CAMPOS}} for r in DnsRegistro.objects.filter(zona=zona)]


def _limpa(lista):
    return [{c: r.get(c, False if c == 'protegido' else None) for c in CAMPOS} for r in lista]


def gerar(zona, lista, serial):
    linhas = ['$TTL 300', SOA.format(serial=serial), '@ IN NS ns1.empresa.test.']
    for r in sorted(lista, key=lambda r: (r['nome'] != '@', r['nome'], r['tipo'], r['valor'])):
        ttl = f" {r['ttl']}" if r.get('ttl') else ''
        if r['tipo'] == 'MX':
            dado = f"{r['prioridade']} {r['valor']}"
        elif r['tipo'] == 'TXT':
            dado = f'"{r["valor"]}"'
        else:
            dado = r['valor']
        linhas.append(f"{r['nome']}{ttl} IN {r['tipo']} {dado}")
    return '\n'.join(linhas) + '\n'


def proximo_serial(zona):
    ultimo = DnsVersao.objects.filter(zona=zona).order_by('-serial').values_list('serial', flat=True).first() or 0
    hoje = int(timezone.localdate().strftime('%Y%m%d')) * 100 + 1
    return max(ultimo + 1, hoje)


def _fim(t, estado, resultado, t0=None):
    t.estado = estado
    t.resultado = (resultado or '')[-4000:]
    t.finalizada = timezone.now()
    if t0 is not None:
        t.duracao_ms = int((time.monotonic() - t0) * 1000)
    t.save()


def _confirmar(v):
    with transaction.atomic():
        DnsRegistro.objects.filter(zona=v.zona).delete()
        DnsRegistro.objects.bulk_create([DnsRegistro(zona=v.zona, **r) for r in v.registros])
        v.situacao = 'aplicada'
        v.save(update_fields=['situacao'])


def aplicar(usuario, zona, nova, origem, chave):
    """Valida, versiona, aplica no servidor e so confirma apos o serial ser servido. Retorna (tarefa, executou)."""
    existente = Tarefa.objects.filter(chave=chave).first()
    if existente:
        return existente, False
    nova = _limpa(nova)
    verificar(nova)
    reconciliar()
    with transaction.atomic():
        if Tarefa.objects.filter(recurso='dns', estado__in=('solicitada', 'execucao', 'desconhecido')).exists():
            raise Ocupado()
        tarefa = Tarefa.objects.create(chave=chave, recurso='dns', acao=origem[:60], usuario=usuario,
                                       parametros={'zona': zona, 'origem': origem})
    serial = proximo_serial(zona)
    conteudo = gerar(zona, nova, serial)
    versao = DnsVersao.objects.create(zona=zona, serial=serial, conteudo=conteudo, registros=nova,
                                      origem=origem[:120], usuario=usuario, tarefa=tarefa)
    tarefa.estado, tarefa.iniciada = 'execucao', timezone.now()
    tarefa.save(update_fields=['estado', 'iniciada'])
    t0 = time.monotonic()
    try:
        rc, out, err = remoto.executar('dns', ['aplicar', zona, str(serial)], entrada=conteudo, timeout=30)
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
    if rc == 0 and f'OK serial={serial}' in out:
        _confirmar(versao)
        _fim(tarefa, 'concluida', saida, t0)
    else:
        versao.situacao = 'recusada' if rc == 3 else 'falha'
        versao.motivo = saida[-300:]
        versao.save(update_fields=['situacao', 'motivo'])
        _fim(tarefa, 'falha', saida or f'código {rc}', t0)
    return tarefa, True


def estado():
    try:
        rc, out, err = remoto.executar('dns', ['estado'], timeout=8)
    except (remoto.TimeoutRemoto, remoto.ErroConexao):
        return {'ativo': 'desconhecido', 'serial': {z: None for z in ZONAS}, 'erro': 'Sem comunicação com o servidor'}
    d = dict(l.split('=', 1) for l in out.splitlines() if '=' in l)
    serial = {z: (int(d[f'serial_{z}']) if d.get(f'serial_{z}', '').strip().isdigit() else None) for z in ZONAS}
    return {'ativo': d.get('ativo', 'desconhecido').strip() or 'desconhecido', 'serial': serial}


def reconciliar():
    limite = timezone.now() - timedelta(seconds=LIMITE_EXECUCAO)
    Tarefa.objects.filter(recurso='dns', estado__in=('solicitada', 'execucao'), criada__lt=limite).update(
        estado='desconhecido', resultado='Execução interrompida sem retorno; reconciliação necessária.')
    pendentes = list(Tarefa.objects.filter(recurso='dns', estado='desconhecido'))
    if not pendentes:
        return 0
    e = estado()
    if e['ativo'] == 'desconhecido':
        return 0
    for t in pendentes:
        v = DnsVersao.objects.filter(tarefa=t).first()
        if v is None:
            _fim(t, 'falha', t.resultado + '\nNenhuma versão gerada; nada foi aplicado.')
            continue
        servido = e['serial'].get(v.zona)
        if servido == v.serial:
            _confirmar(v)
            _fim(t, 'concluida', t.resultado + f'\nConfirmado na reconciliação (serial servido {servido}).')
        else:
            v.situacao, v.motivo = 'falha', f'Reconciliação: servidor serve {servido}, esperado {v.serial}.'
            v.save(update_fields=['situacao', 'motivo'])
            _fim(t, 'falha', t.resultado + '\n' + v.motivo)
    return len(pendentes)


def consultar(nome, tipo):
    nome, tipo = nome.strip().lower().rstrip('.'), tipo.strip().upper()
    if tipo not in TIPOS_CONSULTA:
        raise ErroValidacao('Tipo de consulta inválido.')
    if tipo == 'PTR':
        try:
            nome = str(ipaddress.IPv4Address(nome))
        except ValueError:
            raise ErroValidacao('Para PTR informe um IPv4.')
    elif not _nome_ok(nome):
        raise ErroValidacao('Nome inválido.')
    rc, out, err = remoto.executar('dns', ['consultar', nome, tipo], timeout=10)
    return (out or err).strip() or '(sem resposta)'


def logs(n=200):
    rc, out, err = remoto.executar('dns', ['logs', str(n)], timeout=10)
    return out.splitlines()
