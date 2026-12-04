import re
import uuid

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import agente, auditoria, lab
from .models import ImagemBase, InstanciaVM, PerfilVM, Tarefa
from .permissoes import ESCRITA, LEITURA, papel_requerido, pode_escrever

IDEM = re.compile(r'^[0-9a-f]{32}$')


def _admin(u):
    return u.is_superuser or u.groups.filter(name='administrador').exists()


def _visiveis(u):
    qs = InstanciaVM.objects.select_related('dono', 'perfil', 'imagem')
    return qs if _admin(u) else qs.filter(dono=u)


def _voltar(aba='instancias'):
    return redirect(reverse('lab') + f'?aba={aba}')


@papel_requerido(*LEITURA)
def lab_view(request):
    aba = request.GET.get('aba', 'catalogo')
    if aba not in ('catalogo', 'instancias', 'tarefas', 'host'):
        aba = 'catalogo'
    ctx = {'aba': aba, 'imagens': ImagemBase.objects.filter(ativa=True), 'perfis': PerfilVM.objects.all(),
           'capacidade': lab.capacidade(), 'pode_solicitar': pode_escrever(request.user), 'idem': uuid.uuid4().hex,
           'cota': settings.LAB_COTA_POR_USUARIO, 'user_admin': _admin(request.user)}
    if aba == 'instancias':
        ctx['instancias'] = _visiveis(request.user).exclude(estado='excluida').prefetch_related('eventos')[:50]
        ctx['excluidas'] = _visiveis(request.user).filter(estado='excluida')[:10]
    elif aba == 'tarefas':
        qs = Tarefa.objects.filter(recurso='lab').select_related('usuario')
        ctx['tarefas'] = (qs if _admin(request.user) else qs.filter(usuario=request.user))[:40]
    auditoria.registrar(request, 'lab', 'consultar_' + aba, 'sucesso')
    return render(request, 'servicos/lab.html', ctx)


@require_POST
@papel_requerido(*ESCRITA, servidor='host')
def lab_solicitar(request):
    chave = request.POST.get('idem', '')
    pid, iid = request.POST.get('perfil', ''), request.POST.get('imagem', '')
    perfil = PerfilVM.objects.filter(pk=int(pid)).first() if pid.isdigit() else None
    imagem = ImagemBase.objects.filter(pk=int(iid), ativa=True).first() if iid.isdigit() else None
    if not IDEM.match(chave) or perfil is None or imagem is None:
        auditoria.registrar(request, 'lab', 'solicitar_instancia', 'recusado', {'motivo': 'formulário inválido'})
        messages.error(request, 'Solicitação inválida; recarregue a página.')
        return _voltar('catalogo')
    try:
        tarefa, nova = lab.solicitar(request.user, perfil, imagem, chave)
    except lab.Recusado as e:
        auditoria.registrar(request, 'lab', 'solicitar_instancia', 'recusado', {'motivo': str(e), 'perfil': perfil.nome})
        messages.error(request, f'Recusado: {e}')
        return _voltar('catalogo')
    if nova:
        auditoria.registrar(request, 'lab', 'solicitar_instancia', 'sucesso',
                            {'perfil': perfil.nome, 'imagem': str(imagem), 'tarefa': str(tarefa.id),
                             'instancia': tarefa.parametros.get('nome')}, correlacao=tarefa.id)
        messages.success(request, f'Solicitação registrada (tarefa {tarefa.id}); capacidade reservada. Acompanhe abaixo.')
    else:
        messages.info(request, 'Solicitação repetida: nenhuma VM nova foi criada.')
    return _voltar()


@require_POST
@papel_requerido(*ESCRITA, servidor='host')
def lab_operar(request, iid, acao):
    if acao not in lab.PERMITIDOS:
        return HttpResponseForbidden('Ação inexistente.')
    inst = get_object_or_404(InstanciaVM, pk=iid)
    if inst.dono_id != request.user.id and not (_admin(request.user) and acao in ('desligar', 'excluir')):
        auditoria.registrar(request, 'lab', acao + '_instancia', 'negado', {'instancia': inst.nome, 'dono': inst.dono.username})
        return HttpResponseForbidden('Não autorizado: a instância pertence a outro usuário.')
    chave = request.POST.get('idem', '')
    if not IDEM.match(chave):
        messages.error(request, 'Formulário inválido; recarregue a página.')
        return _voltar()
    try:
        tarefa, nova = lab.operar(request.user, inst, acao, chave)
    except lab.Recusado as e:
        auditoria.registrar(request, 'lab', acao + '_instancia', 'recusado', {'instancia': inst.nome, 'motivo': str(e)})
        messages.error(request, f'Recusado: {e}')
        return _voltar()
    if nova:
        auditoria.registrar(request, 'lab', acao + '_instancia', 'sucesso',
                            {'instancia': inst.nome, 'tarefa': str(tarefa.id)}, correlacao=tarefa.id)
        messages.success(request, f'Tarefa {tarefa.id} registrada: {acao} {inst.nome}.')
    return _voltar()


@papel_requerido(*ESCRITA, servidor='host')
def lab_acesso(request, iid):
    inst = get_object_or_404(InstanciaVM, pk=iid)
    if inst.dono_id != request.user.id:
        auditoria.registrar(request, 'lab', 'revelar_acesso', 'negado', {'instancia': inst.nome, 'dono': inst.dono.username})
        return HttpResponseForbidden('Não autorizado: somente o dono acessa os dados de conexão.')
    if inst.estado != 'disponivel':
        messages.error(request, 'Acesso liberado somente com a instância disponível (RDP confirmado).')
        return _voltar()
    auditoria.registrar(request, 'lab', 'revelar_acesso', 'sucesso', {'instancia': inst.nome, 'ip': inst.ip})
    resp = render(request, 'servicos/lab_acesso.html', {'inst': inst, 'senha': lab.decifrar(inst.senha_cifrada)})
    resp['Cache-Control'] = 'no-store'
    return resp


@papel_requerido(*LEITURA)
def api_lab_estado(request):
    host, erro, medidos = None, None, {}
    try:
        _, inv = agente.chamar('GET', '/inventario', timeout=15)
        host = inv.get('host')
        medidos = {v['nome']: v.get('medido', {}) for v in inv.get('instancias', [])}
    except (agente.AgenteIndisponivel, agente.AgenteErro) as e:
        erro = f'Agente indisponível ({e})'
    insts = [{'id': i.id, 'nome': i.nome, 'estado': i.estado, 'estado_texto': i.get_estado_display(), 'ip': i.ip,
              'dono': i.dono.username, 'atribuido': f'{i.perfil.cpus} vCPU / {i.perfil.memoria_mb} MiB',
              'medido': medidos.get(i.nome, {})}
             for i in _visiveis(request.user).exclude(estado='excluida')[:50]]
    return JsonResponse({'coletado_em': timezone.localtime().strftime('%H:%M:%S'),
                         'origem': 'agente no host físico (192.168.56.1) + banco do console',
                         'host': host, 'agente_erro': erro, 'capacidade': lab.capacidade(), 'instancias': insts})
