import re
import uuid

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import auditoria, base, remoto
from .models import ConfigVersao, Tarefa
from .permissoes import ADMIN, ESCRITA, LEITURA, eh_admin, papel_requerido, pode_escrever

IDEM = re.compile(r'^[0-9a-f]{32}$')


def _voltar(aba='servicos'):
    return redirect(reverse('base') + f'?aba={aba}')


@papel_requerido(*LEITURA)
def base_view(request):
    aba = request.GET.get('aba', 'servicos')
    aba = aba if aba in ('servicos', 'config', 'logs') else 'servicos'
    ctx = {'aba': aba, 'servicos': base.SERVICOS, 'idem': uuid.uuid4().hex, 'pode_escrever': pode_escrever(request.user),
           'pode_admin': eh_admin(request.user), 'servidor': '192.168.100.10 (nobo)'}
    if aba == 'servicos':
        ctx['tarefas'] = Tarefa.objects.filter(recurso__startswith='base:').select_related('usuario')[:15]
    elif aba == 'config':
        ctx['parametros'] = [{'id': p, 'servico': s, 'rotulo': r, 'min': mn, 'max': mx, 'unidade': u, 'atual': base.config_ler(p)}
                             for p, (s, r, mn, mx, u) in base.PARAMETROS.items()]
        ctx['versoes'] = ConfigVersao.objects.select_related('usuario')[:30]
    else:
        u = request.GET.get('u', 'vsftpd')
        u = u if u in base.SERVICOS else 'vsftpd'
        q = request.GET.get('q', '').strip()[:80]
        ctx.update({'u': u, 'q': q})
        try:
            linhas = base.logs(u)
            if q:
                linhas = [l for l in linhas if q.lower() in l.lower()]
            ctx['pagina'] = Paginator(list(reversed(linhas)), 25).get_page(request.GET.get('p'))
        except remoto.TimeoutRemoto:
            ctx['logs_erro'] = 'Logs indisponíveis (tempo esgotado).'
    auditoria.registrar(request, 'base', 'consultar_' + aba, 'sucesso')
    return render(request, 'servicos/base_servicos.html', ctx)


@require_POST
@papel_requerido(*ESCRITA)
def base_acao(request):
    u, op, chave = request.POST.get('unidade', ''), request.POST.get('op', ''), request.POST.get('idem', '')
    if not IDEM.match(chave):
        messages.error(request, 'Formulário inválido ou expirado; recarregue a página.')
        return _voltar()
    try:
        t, nova = base.acao(request.user, u, op, chave)
    except base.ErroValidacao as e:
        auditoria.registrar(request, 'base', f'{op}_{u}'[:60], 'recusado', {'motivo': str(e)})
        messages.error(request, f'Recusado: {e}')
        return _voltar()
    if nova:
        res = {'concluida': 'sucesso', 'falha': 'falha'}.get(t.estado, 'desconhecido')
        auditoria.registrar(request, 'base', f'{op}_{u}', res, {'tarefa': str(t.id), 'resultado': t.resultado[:300]}, correlacao=t.id)
    if t.estado == 'concluida':
        messages.success(request, f'Concluído e verificado: {t.resultado}')
    elif t.estado == 'desconhecido':
        messages.warning(request, t.resultado)
    else:
        messages.error(request, f'Falha (estado verificado após a operação): {t.resultado}')
    return _voltar()


def _registrar_config(request, v, acao):
    res = {'aplicada': 'sucesso', 'recusada': 'recusado', 'falha': 'falha'}.get(v.situacao, 'desconhecido')
    auditoria.registrar(request, 'base', acao, res, {'parametro': v.parametro, 'antes': v.anterior, 'depois': v.valor, 'motivo': v.motivo})
    (messages.success if v.situacao == 'aplicada' else messages.error)(request, f'{v.get_situacao_display()}: {v.parametro} = {v.valor} ({v.motivo})')


@require_POST
@papel_requerido(*ADMIN)
def base_config(request):
    try:
        v = base.config_aplicar(request.user, request.POST.get('parametro', ''), request.POST.get('valor', '')[:12])
    except base.ErroValidacao as e:
        auditoria.registrar(request, 'base', 'alterar_configuracao', 'recusado', {'parametro': request.POST.get('parametro', '')[:40], 'motivo': str(e)})
        messages.error(request, f'Recusado pela validação: {e} Nada foi alterado.')
        return _voltar('config')
    _registrar_config(request, v, 'alterar_configuracao')
    return _voltar('config')


@require_POST
@papel_requerido(*ADMIN)
def base_restaurar(request, vid):
    v = get_object_or_404(ConfigVersao, pk=vid, situacao='aplicada')
    if v.anterior is None:
        messages.error(request, 'Esta versão não tem valor anterior registrado.')
        return _voltar('config')
    nv = base.config_aplicar(request.user, v.parametro, str(v.anterior), origem=f'restaurar versão #{v.id}')
    _registrar_config(request, nv, 'restaurar_configuracao')
    return _voltar('config')


@papel_requerido(*LEITURA)
def api_base_estado(request):
    estados, f = base.todos()
    return JsonResponse({'coletado_em': timezone.localtime().strftime('%H:%M:%S'),
                         'origem': 'systemctl + teste TCP da porta no servidor (SSH; o SSH pelo canal local)',
                         'servicos': [{'id': u, 'nome': base.SERVICOS[u][0], 'porta': base.SERVICOS[u][1], **e} for u, e in estados.items()],
                         'fila': f})
