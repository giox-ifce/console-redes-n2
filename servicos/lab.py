"""Laboratorio virtual: admissao (cota e capacidade em transacao), executor, prontidao (RDP) e reconciliacao."""
import logging
import secrets
import socket
import string
import time
from datetime import timedelta
from pathlib import Path

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from . import agente, dhcp, remoto
from .models import CapacidadeLab, EventoInstancia, InstanciaVM, Tarefa

log = logging.getLogger('servicos.lab')
ATIVOS = ('solicitada', 'criando', 'iniciando', 'disponivel', 'excluindo')   # consomem CPU/RAM
VIVOS = ATIVOS + ('desligada',)                                              # contam na cota (disco ocupado)
PERMITIDOS = {'iniciar': ('desligada',), 'desligar': ('disponivel',), 'excluir': ('desligada', 'disponivel', 'falha')}
PENDENTES = ('solicitada', 'execucao', 'desconhecido')
PRONTIDAO_S = 300


class Recusado(Exception):
    pass


def _fernet():
    return Fernet(Path(settings.LAB_CHAVE_ARQ).expanduser().read_bytes().strip())


def cifrar(texto):
    return _fernet().encrypt(texto.encode()).decode()


def decifrar(texto):
    return _fernet().decrypt(texto.encode()).decode()


def mudar(inst, novo, detalhe=''):
    antigo = inst.estado
    inst.estado, inst.reserva_ativa = novo, novo in ATIVOS
    inst.save(update_fields=['estado', 'reserva_ativa', 'atualizada'])
    EventoInstancia.objects.create(instancia=inst, de=antigo, para=novo, detalhe=detalhe[:300])


def anotar(t, detalhe):
    """Registra na linha do tempo da instancia um evento sem mudanca de estado (falha, reconciliacao)."""
    inst = InstanciaVM.objects.filter(pk=t.parametros.get('instancia')).first()
    if inst:
        EventoInstancia.objects.create(instancia=inst, de=inst.estado, para=inst.estado, detalhe=detalhe[:300])


def capacidade():
    u = InstanciaVM.objects.filter(reserva_ativa=True).aggregate(c=Sum('perfil__cpus'), m=Sum('perfil__memoria_mb'))
    return {'cpus_limite': settings.LAB_LIMITE_CPUS, 'memoria_limite_mb': settings.LAB_LIMITE_MEMORIA_MB,
            'cpus_reservadas': u['c'] or 0, 'memoria_reservada_mb': u['m'] or 0}


def _travar():
    CapacidadeLab.objects.get_or_create(pk=1)
    CapacidadeLab.objects.filter(pk=1).update(versao=F('versao') + 1)   # trava de escrita ate o fim da transacao


def _verificar_capacidade(perfil):
    c = capacidade()
    if (c['cpus_reservadas'] + perfil.cpus > c['cpus_limite']
            or c['memoria_reservada_mb'] + perfil.memoria_mb > c['memoria_limite_mb']):
        raise Recusado(f'Capacidade insuficiente: já reservados {c["cpus_reservadas"]} de {c["cpus_limite"]} vCPU e '
                       f'{c["memoria_reservada_mb"]} de {c["memoria_limite_mb"]} MiB; o perfil pede '
                       f'{perfil.cpus} vCPU e {perfil.memoria_mb} MiB.')


def _mac_unico():
    while True:
        mac = '080027' + secrets.token_hex(3).upper()
        if not InstanciaVM.objects.filter(mac=mac).exists():
            return mac


def solicitar(usuario, perfil, imagem, chave):
    existente = Tarefa.objects.filter(chave=chave).first()
    if existente:
        return existente, False
    with transaction.atomic():
        _travar()
        if InstanciaVM.objects.filter(dono=usuario, estado__in=VIVOS).count() >= settings.LAB_COTA_POR_USUARIO:
            raise Recusado(f'Cota excedida: cada usuário pode ter {settings.LAB_COTA_POR_USUARIO} instância(s), '
                           'inclusive desligada. Exclua a atual antes de pedir outra.')
        _verificar_capacidade(perfil)
        opid = secrets.token_hex(16)
        senha = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(16))
        inst = InstanciaVM.objects.create(opid=opid, nome='LAB-' + opid[:8].upper(), hostname='lab-' + opid[:8],
                                          dono=usuario, perfil=perfil, imagem=imagem, mac=_mac_unico(),
                                          senha_cifrada=cifrar(senha), estado='solicitada', reserva_ativa=True)
        EventoInstancia.objects.create(instancia=inst, para='solicitada', detalhe=f'perfil {perfil.nome}, imagem {imagem}')
        tarefa = Tarefa.objects.create(chave=chave, recurso='lab', acao='criar', usuario=usuario,
                                       parametros={'instancia': inst.id, 'nome': inst.nome})
    return tarefa, True


def operar(usuario, inst, acao, chave):
    existente = Tarefa.objects.filter(chave=chave).first()
    if existente:
        return existente, False
    with transaction.atomic():
        _travar()
        inst.refresh_from_db()
        if Tarefa.objects.filter(recurso='lab', estado__in=PENDENTES, parametros__instancia=inst.id).exists():
            raise Recusado('Já existe uma tarefa em andamento para esta instância.')
        if inst.estado not in PERMITIDOS[acao]:
            raise Recusado(f'A ação "{acao}" não é permitida no estado "{inst.get_estado_display()}".')
        if acao == 'iniciar':
            _verificar_capacidade(inst.perfil)
            mudar(inst, 'iniciando', 'capacidade reservada para reinício')
        elif acao == 'excluir':
            mudar(inst, 'excluindo')
        tarefa = Tarefa.objects.create(chave=chave, recurso='lab', acao=acao, usuario=usuario,
                                       parametros={'instancia': inst.id, 'nome': inst.nome})
    return tarefa, True


def endereco_por_mac(mac):
    alvo = ':'.join(mac[i:i + 2] for i in range(0, 12, 2)).lower()
    try:
        lista = dhcp.concessoes()
    except (remoto.TimeoutRemoto, remoto.ErroConexao):
        return None
    for c in lista:
        if c['mac'] == alvo and c['situacao'] == 'ativa':
            return c['ip']
    return None


def rdp_responde(ip):
    try:
        with socket.create_connection((ip, 3389), timeout=2):
            return True
    except OSError:
        return False


def _fim(t, estado, resultado, t0=None):
    t.estado, t.resultado, t.finalizada = estado, (resultado or '')[-4000:], timezone.now()
    if t0 is not None:
        t.duracao_ms = int((time.monotonic() - t0) * 1000)
    t.save()


def _subir(inst, t):
    if inst.estado != 'iniciando':
        mudar(inst, 'iniciando')
    agente.chamar('POST', f'/instancias/{inst.nome}/iniciar', timeout=120)
    inicio = time.monotonic()
    while time.monotonic() - inicio < PRONTIDAO_S:
        ip = endereco_por_mac(inst.mac)
        if ip and rdp_responde(ip):
            inst.ip = ip
            inst.pronta_em_s = int((timezone.now() - (t.iniciada or timezone.now())).total_seconds())
            inst.save(update_fields=['ip', 'pronta_em_s'])
            mudar(inst, 'disponivel', f'RDP respondendo em {ip}:3389')
            return f'Disponível em {ip}:3389 ({inst.pronta_em_s} s até a prontidão).'
        time.sleep(5)
    raise RuntimeError(f'Prontidão não confirmada em {PRONTIDAO_S} s: o RDP não respondeu.')


def _criar(inst, t):
    mudar(inst, 'criando')
    _, r = agente.chamar('POST', '/instancias', {
        'opid': inst.opid, 'nome': inst.nome, 'mac': inst.mac, 'hostname': inst.hostname,
        'senha': decifrar(inst.senha_cifrada), 'dono': inst.dono.username,
        'snapshot': inst.imagem.snapshot, 'cpus': inst.perfil.cpus, 'memoria_mb': inst.perfil.memoria_mb}, timeout=240)
    inst.uuid_vbox = str(r.get('uuid', ''))[:36]
    inst.save(update_fields=['uuid_vbox'])
    return _subir(inst, t)


def _desligar(inst, t):
    agente.chamar('POST', f'/instancias/{inst.nome}/desligar', {}, timeout=30)
    for _ in range(24):
        time.sleep(5)
        if agente.chamar('GET', f'/instancias/{inst.nome}', timeout=30)[1].get('estado') == 'poweroff':
            mudar(inst, 'desligada', 'desligamento ACPI confirmado pelo hipervisor')
            return 'Desligada (ACPI confirmado pelo hipervisor); disco preservado, CPU/RAM liberadas.'
    agente.chamar('POST', f'/instancias/{inst.nome}/desligar', {'forcar': True}, timeout=30)
    time.sleep(3)
    mudar(inst, 'desligada', 'ACPI sem resposta em 120 s; desligamento forçado')
    return 'Desligada à força (o convidado não atendeu ao ACPI em 120 s).'


def _excluir(inst, t):
    try:
        agente.chamar('DELETE', f'/instancias/{inst.nome}', {'uuid': inst.uuid_vbox}, timeout=150)
    except agente.AgenteErro as e:
        if e.status != 404:
            raise
    inst.ip, inst.senha_cifrada = None, ''
    inst.save(update_fields=['ip', 'senha_cifrada'])
    mudar(inst, 'excluida', 'clone e disco removidos no host; base e demais VMs preservadas')
    return 'Excluída: clone e disco da instância removidos; imagem-base preservada.'


def _falhar(inst, t, erro, t0):
    limpeza = ''
    if t.acao == 'criar':
        try:
            _, d = agente.chamar('GET', f'/instancias/{inst.nome}', timeout=30)
            if d.get('opid') == inst.opid:
                agente.chamar('DELETE', f'/instancias/{inst.nome}', {'uuid': d.get('uuid', '')}, timeout=150)
                limpeza = ' | recuperação: clone parcial desta operação removido do host'
        except agente.AgenteErro as e:
            limpeza = ' | recuperação: nada a remover no host' if e.status == 404 else f' | recuperação pendente ({e.msg})'
        except agente.AgenteIndisponivel:
            limpeza = ' | recuperação pendente: agente indisponível'
        inst.erro = erro[:300]
        inst.save(update_fields=['erro'])
        mudar(inst, 'falha', erro + limpeza)
    elif t.acao == 'iniciar':
        try:
            agente.chamar('POST', f'/instancias/{inst.nome}/desligar', {'forcar': True}, timeout=30)
        except (agente.AgenteErro, agente.AgenteIndisponivel):
            pass
        mudar(inst, 'desligada', 'prontidão não confirmada; VM desligada e reserva liberada')
    elif t.acao == 'excluir':
        mudar(inst, 'falha', 'falha na exclusão: ' + erro)
    _fim(t, 'falha', erro + limpeza, t0)


def processar_uma():
    with transaction.atomic():
        t = Tarefa.objects.filter(recurso='lab', estado='solicitada').order_by('criada').first()
        if t is None:
            return False
        t.estado, t.iniciada = 'execucao', timezone.now()
        t.save(update_fields=['estado', 'iniciada'])
    t0 = time.monotonic()
    inst = InstanciaVM.objects.select_related('perfil', 'dono').get(pk=t.parametros['instancia'])
    log.info('tarefa %s: %s %s', t.id, t.acao, inst.nome)
    try:
        msg = {'criar': _criar, 'iniciar': _subir, 'desligar': _desligar, 'excluir': _excluir}[t.acao](inst, t)
        _fim(t, 'concluida', msg, t0)
    except agente.AgenteIndisponivel as e:
        _fim(t, 'desconhecido', (t.resultado + f'\nAgente indisponível ({e}): a operação pode ter ocorrido; '
                                'será reconciliada e repetida (operações idempotentes).').strip(), t0)
        anotar(t, f'agente indisponível ({e}); resultado desconhecido, aguardando reconciliação')
    except Exception as e:
        log.exception('falha na tarefa %s', t.id)
        _falhar(inst, t, str(e)[:300], t0)
    return True


def reconciliar():
    """Compara banco e host; retoma tarefas sem resultado conhecido. Retorna o inventario ou None."""
    try:
        _, inv = agente.chamar('GET', '/inventario', timeout=20)
    except (agente.AgenteIndisponivel, agente.AgenteErro):
        return None
    limite = timezone.now() - timedelta(seconds=PRONTIDAO_S + 180)
    Tarefa.objects.filter(recurso='lab', estado='execucao', iniciada__lt=limite).update(
        estado='desconhecido', resultado='Execução sem retorno; reconciliação necessária.')
    for t in Tarefa.objects.filter(recurso='lab', estado='desconhecido'):
        t.estado = 'solicitada'
        t.resultado = (t.resultado + '\nReconciliada: agente respondeu; tarefa reenfileirada (operação idempotente).')[-4000:]
        t.save(update_fields=['estado', 'resultado'])
        anotar(t, 'reconciliação: agente respondeu; tarefa reenfileirada')
    no_host = {v['nome']: v for v in inv.get('instancias', [])}
    ocupadas = set(Tarefa.objects.filter(recurso='lab', estado__in=PENDENTES)
                   .values_list('parametros__instancia', flat=True))
    for inst in InstanciaVM.objects.filter(estado__in=('disponivel', 'desligada')).exclude(id__in=ocupadas):
        v = no_host.get(inst.nome)
        if v is None:
            try:
                agente.chamar('GET', f'/instancias/{inst.nome}', timeout=20)
                continue   # existe no host; apenas ausente do inventario neste ciclo
            except agente.AgenteErro as e:
                if e.status != 404:
                    continue
            except agente.AgenteIndisponivel:
                continue
            mudar(inst, 'falha', 'reconciliação: VM inexistente no host (confirmado com 404)')
        elif inst.estado == 'disponivel' and v.get('estado') != 'running':
            mudar(inst, 'desligada', f'reconciliação: VM {v.get("estado")} no host')
    conhecidas = set(InstanciaVM.objects.exclude(estado='excluida').values_list('nome', flat=True))
    inv['orfas'] = [n for n in no_host if n not in conhecidas]
    return inv
