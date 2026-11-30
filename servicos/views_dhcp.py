import re
import uuid

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import auditoria, dhcp, remoto
from .models import DhcpReserva, DhcpVersao, Tarefa
from .permissoes import ADMIN, ESCRITA, LEITURA, papel_requerido, pode_escrever

SERVIDOR = '192.168.100.10 (nobo)'
IDEM = re.compile(r'^[0-9a-f]{32}$')


def _eh_admin(u):
    return u.is_superuser or u.groups.filter(name='administrador').exists()


def _voltar(aba='reservas', tarefa=None):
    url = reverse('dhcp') + f'?aba={aba}'
    return redirect(url + (f'&tarefa={tarefa.id}' if tarefa else ''))


def _executar(request, lista, origem, detalhes):
    chave = request.POST.get('idem', '')
    if not IDEM.match(chave):
        return None, 'Formulário inválido ou expirado; recarregue a página.'
    try:
        tarefa, executou = dhcp.aplicar(request.user, lista, origem, chave)
    except dhcp.Ocupado:
        auditoria.registrar(request, 'dhcp', origem, 'recusado', {**detalhes, 'motivo': 'operacao DHCP pendente'})
        return None, 'Há outra operação de DHCP em andamento ou com resultado desconhecido. Aguarde a reconciliação.'
    except dhcp.ErroValidacao as e:
        auditoria.registrar(request, 'dhcp', origem, 'recusado', {**detalhes, 'motivo': str(e)})
        return None, f'Recusado pela validação: {e} Nada foi alterado.'
    if executou:
        res = {'concluida': 'sucesso', 'falha': 'falha', 'desconhecido': 'desconhecido'}.get(tarefa.estado, tarefa.estado)
        auditoria.registrar(request, 'dhcp', origem, res, {**detalhes, 'tarefa': str(tarefa.id)}, correlacao=tarefa.id)
    return tarefa, None


def _mensagem(request, tarefa, erro):
    if erro:
        messages.error(request, erro)
    elif tarefa.estado == 'concluida':
        messages.success(request, 'Concluído: configuração validada pelo Kea, aplicada e serviço ativo confirmado.')
    elif tarefa.estado == 'desconhecido':
        messages.warning(request, 'Resultado desconhecido (tempo esgotado). O console reconcilia antes de nova alteração.')
    else:
        messages.error(request, 'Falha: alteração não aplicada; a configuração válida foi mantida. ' + tarefa.resultado[-300:])


@papel_requerido(*LEITURA)
def dhcp_view(request):
    dhcp.reconciliar()
    aba = request.GET.get('aba', 'resumo')
    if aba not in ('resumo', 'concessoes', 'reservas', 'config', 'logs'):
        aba = 'resumo'
    ctx = {'aba': aba, 'servidor': SERVIDOR, 'pode_escrever': pode_escrever(request.user),
           'pode_admin': _eh_admin(request.user), 'idem': uuid.uuid4().hex,
           'rede': str(dhcp.REDE), 'pool': f'{dhcp.POOL[0]} – {dhcp.POOL[1]}', 'iface': dhcp.IFACE,
           'dns': dhcp.DNS, 'dominio': dhcp.DOMINIO, 'tempos': dhcp.TEMPOS}
    tid = request.GET.get('tarefa')
    if tid:
        try:
            ctx['tarefa'] = Tarefa.objects.filter(pk=uuid.UUID(tid), recurso='dhcp').first()
        except ValueError:
            pass
    if aba == 'concessoes':
        try:
            ctx['concessoes'] = dhcp.concessoes()
        except (remoto.TimeoutRemoto, remoto.ErroConexao):
            ctx['concessoes_erro'] = 'Concessões indisponíveis: sem comunicação com o servidor.'
    elif aba == 'reservas':
        ctx['reservas'] = DhcpReserva.objects.all()
        eid = request.GET.get('editar', '')
        if eid.isdigit():
            ctx['editar'] = DhcpReserva.objects.filter(pk=int(eid)).first()
    elif aba == 'config':
        versoes = list(DhcpVersao.objects.select_related('usuario')[:30])
        atual = DhcpVersao.objects.filter(situacao='aplicada').order_by('-numero').first()
        for v in versoes:
            v.atual = atual is not None and v.pk == atual.pk
        ctx.update({'versoes': versoes, 'atual': atual,
                    'tarefas': Tarefa.objects.filter(recurso='dhcp').select_related('usuario')[:15]})
    elif aba == 'logs':
        q = request.GET.get('q', '').strip()[:80]
        ctx['q'] = q
        try:
            linhas = dhcp.logs(200)
            if q:
                linhas = [l for l in linhas if q.lower() in l.lower()]
            ctx['pagina'] = Paginator(list(reversed(linhas)), 25).get_page(request.GET.get('p'))
        except (remoto.TimeoutRemoto, remoto.ErroConexao):
            ctx['logs_erro'] = 'Logs indisponíveis: sem comunicação com o servidor.'
    auditoria.registrar(request, 'dhcp', 'consultar_' + aba, 'sucesso')
    return render(request, 'servicos/dhcp.html', ctx)


@require_POST
@papel_requerido(*ESCRITA)
def dhcp_salvar(request):
    dados = {k: request.POST.get(k, '')[:200] for k in ('mac', 'ip', 'hostname', 'descricao')}
    rid = request.POST.get('id', '')
    acao = 'alterar_reserva' if rid else 'criar_reserva'
    antes = None
    try:
        novo = dhcp.normalizar(dados)
        lista = dhcp.reservas()
        if rid:
            alvo = DhcpReserva.objects.filter(pk=int(rid)).first() if rid.isdigit() else None
            if alvo is None:
                raise dhcp.ErroValidacao('Reserva inexistente.')
            antes = {c: getattr(alvo, c) for c in dhcp.CAMPOS}
            lista = [r for r in lista if r['id'] != alvo.id]
        lista.append(novo)
        dhcp.verificar(lista)
        try:
            conflito = dhcp.conflito_concessao(novo, dhcp.concessoes())
        except (remoto.TimeoutRemoto, remoto.ErroConexao):
            raise dhcp.ErroValidacao('Não foi possível consultar as concessões para verificar conflito.')
        if conflito:
            raise dhcp.ErroValidacao(conflito)
    except dhcp.ErroValidacao as e:
        auditoria.registrar(request, 'dhcp', acao, 'recusado', {'motivo': str(e), 'entrada': dados})
        messages.error(request, f'Recusado pela validação: {e} Nada foi alterado.')
        return _voltar()
    tarefa, erro = _executar(request, lista, acao, {'antes': antes, 'depois': novo})
    _mensagem(request, tarefa, erro)
    return _voltar(tarefa=tarefa)


@require_POST
@papel_requerido(*ESCRITA)
def dhcp_remover(request, rid):
    alvo = get_object_or_404(DhcpReserva, pk=rid)
    antes = {c: getattr(alvo, c) for c in dhcp.CAMPOS}
    lista = [r for r in dhcp.reservas() if r['id'] != alvo.id]
    tarefa, erro = _executar(request, lista, 'remover_reserva', {'antes': antes})
    _mensagem(request, tarefa, erro)
    if tarefa and tarefa.estado == 'concluida':
        messages.info(request, 'A concessão ativa desse cliente não é revogada agora; ela muda na próxima renovação.')
    return _voltar(tarefa=tarefa)


@require_POST
@papel_requerido(*ADMIN)
def dhcp_restaurar(request, vid):
    v = get_object_or_404(DhcpVersao, pk=vid, situacao='aplicada')
    tarefa, erro = _executar(request, v.reservas, 'restaurar_versao', {'versao_restaurada': v.numero})
    _mensagem(request, tarefa, erro)
    return _voltar('config', tarefa)


@papel_requerido(*LEITURA)
def api_dhcp_estado(request):
    e = dhcp.estado()
    try:
        ativas = sum(1 for c in dhcp.concessoes() if c['situacao'] == 'ativa')
    except (remoto.TimeoutRemoto, remoto.ErroConexao):
        ativas = None
    atual = DhcpVersao.objects.filter(situacao='aplicada').order_by('-numero').first()
    t = Tarefa.objects.filter(recurso='dhcp').first()
    return JsonResponse({
        'coletado_em': timezone.localtime().strftime('%H:%M:%S'),
        'origem': 'systemctl + ss + memfile do Kea no servidor, via SSH',
        'ativo': e['ativo'], 'porta67': e['porta67'], 'concessoes_ativas': ativas,
        'versao': atual.numero if atual else None,
        'sincronizado': bool(atual and e['sha256'] == atual.sha256), 'erro': e.get('erro'),
        'tarefa': t and {'acao': t.acao, 'estado': t.get_estado_display()}})
