import re
import uuid

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import auditoria, dns, remoto
from .models import DnsRegistro, DnsVersao, Tarefa
from .permissoes import ADMIN, ESCRITA, LEITURA, papel_requerido, pode_escrever

SERVIDOR = '192.168.100.10 (nobo)'
IDEM = re.compile(r'^[0-9a-f]{32}$')


def _eh_admin(u):
    return u.is_superuser or u.groups.filter(name='administrador').exists()


def _voltar(aba='registros', tarefa=None):
    url = reverse('dns') + f'?aba={aba}'
    return redirect(url + (f'&tarefa={tarefa.id}' if tarefa else ''))


def _executar(request, zona, lista, origem, detalhes):
    chave = request.POST.get('idem', '')
    if not IDEM.match(chave):
        return None, 'Formulário inválido ou expirado; recarregue a página.'
    try:
        tarefa, executou = dns.aplicar(request.user, zona, lista, origem, chave)
    except dns.Ocupado:
        auditoria.registrar(request, 'dns', origem, 'recusado', {**detalhes, 'motivo': 'operacao DNS pendente'})
        return None, 'Há outra operação de DNS em andamento ou com resultado desconhecido. Aguarde a reconciliação.'
    except dns.ErroValidacao as e:
        auditoria.registrar(request, 'dns', origem, 'recusado', {**detalhes, 'motivo': str(e)})
        return None, f'Recusado pela validação: {e} Nada foi alterado.'
    if executou:
        res = {'concluida': 'sucesso', 'falha': 'falha', 'desconhecido': 'desconhecido'}.get(tarefa.estado, tarefa.estado)
        auditoria.registrar(request, 'dns', origem, res, {**detalhes, 'tarefa': str(tarefa.id)}, correlacao=tarefa.id)
    return tarefa, None


def _mensagem(request, tarefa, erro):
    if erro:
        messages.error(request, erro)
    elif tarefa.estado == 'concluida':
        messages.success(request, 'Concluído: zona validada, recarregada e confirmada pelo servidor (' +
                         (tarefa.resultado.splitlines()[-1] if tarefa.resultado else '') + ').')
    elif tarefa.estado == 'desconhecido':
        messages.warning(request, 'Resultado desconhecido (tempo esgotado). O console reconcilia antes de nova alteração.')
    else:
        messages.error(request, 'Falha: alteração não aplicada; a versão válida foi mantida. ' + tarefa.resultado[-300:])


@papel_requerido(*LEITURA)
def dns_view(request):
    dns.reconciliar()
    aba = request.GET.get('aba', 'resumo')
    if aba not in ('resumo', 'registros', 'versoes', 'logs'):
        aba = 'resumo'
    ctx = {'aba': aba, 'servidor': SERVIDOR, 'zonas': dns.ZONAS, 'tipos': ('A', 'CNAME', 'MX', 'TXT', 'PTR'),
           'pode_escrever': pode_escrever(request.user), 'pode_admin': _eh_admin(request.user),
           'idem': uuid.uuid4().hex}
    tid = request.GET.get('tarefa')
    if tid:
        try:
            ctx['tarefa'] = Tarefa.objects.filter(pk=uuid.UUID(tid), recurso='dns').first()
        except ValueError:
            pass
    if aba == 'resumo':
        ctx['tipos_consulta'] = dns.TIPOS_CONSULTA
        qn, qt = request.GET.get('q_nome', '').strip()[:253], request.GET.get('q_tipo', 'A')
        ctx['q_nome'], ctx['q_tipo'] = qn, qt
        if qn:
            try:
                ctx['consulta'] = dns.consultar(qn, qt)
            except dns.ErroValidacao as e:
                ctx['consulta_erro'] = str(e)
            except (remoto.TimeoutRemoto, remoto.ErroConexao):
                ctx['consulta_erro'] = 'Sem comunicação com o servidor (estado desconhecido).'
    elif aba == 'registros':
        ctx['registros'] = DnsRegistro.objects.all()
        eid = request.GET.get('editar', '')
        if eid.isdigit():
            ctx['editar'] = DnsRegistro.objects.filter(pk=int(eid), protegido=False).first()
    elif aba == 'versoes':
        atuais = set(filter(None, (DnsVersao.objects.filter(zona=z, situacao='aplicada').order_by('-serial')
                                   .values_list('pk', flat=True).first() for z in dns.ZONAS)))
        versoes = list(DnsVersao.objects.select_related('usuario')[:40])
        for v in versoes:
            v.atual = v.pk in atuais
        ctx['versoes'] = versoes
        ctx['tarefas'] = Tarefa.objects.filter(recurso='dns').select_related('usuario')[:20]
    else:
        q = request.GET.get('q', '').strip()[:80]
        ctx['q'] = q
        try:
            linhas = dns.logs(200)
            if q:
                linhas = [l for l in linhas if q.lower() in l.lower()]
            ctx['pagina'] = Paginator(list(reversed(linhas)), 25).get_page(request.GET.get('p'))
        except (remoto.TimeoutRemoto, remoto.ErroConexao):
            ctx['logs_erro'] = 'Logs indisponíveis: sem comunicação com o servidor.'
    auditoria.registrar(request, 'dns', 'consultar_' + aba, 'sucesso',
                        {'consulta': ctx.get('q_nome')} if ctx.get('q_nome') else None)
    return render(request, 'servicos/dns.html', ctx)


@require_POST
@papel_requerido(*ESCRITA)
def dns_salvar(request):
    dados = {k: request.POST.get(k, '')[:300] for k in ('zona', 'nome', 'tipo', 'valor', 'prioridade', 'ttl')}
    rid = request.POST.get('id', '')
    acao = 'alterar_registro' if rid else 'criar_registro'
    antes = None
    try:
        novo = dns.normalizar(dados)
        lista = dns.registros(novo['zona'])
        if rid:
            alvo = DnsRegistro.objects.filter(pk=int(rid)).first() if rid.isdigit() else None
            if alvo is None:
                raise dns.ErroValidacao('Registro inexistente.')
            if alvo.protegido:
                raise dns.ErroValidacao('Registro protegido (servidor de nomes) não pode ser alterado.')
            if alvo.zona != novo['zona']:
                raise dns.ErroValidacao('Não é permitido mudar a zona de um registro existente.')
            antes = {c: getattr(alvo, c) for c in ('nome', 'tipo', 'valor', 'prioridade', 'ttl')}
            lista = [r for r in lista if r['id'] != alvo.id]
        lista.append(novo)
        dns.verificar(lista)
    except dns.ErroValidacao as e:
        auditoria.registrar(request, 'dns', acao, 'recusado', {'motivo': str(e), 'entrada': dados})
        messages.error(request, f'Recusado pela validação: {e} Nada foi alterado.')
        return _voltar()
    tarefa, erro = _executar(request, novo['zona'], lista, acao, {'antes': antes, 'depois': novo})
    _mensagem(request, tarefa, erro)
    return _voltar(tarefa=tarefa)


@require_POST
@papel_requerido(*ESCRITA)
def dns_remover(request, rid):
    alvo = get_object_or_404(DnsRegistro, pk=rid)
    antes = {c: getattr(alvo, c) for c in ('zona', 'nome', 'tipo', 'valor', 'prioridade', 'ttl')}
    if alvo.protegido:
        auditoria.registrar(request, 'dns', 'remover_registro', 'recusado', {'antes': antes, 'motivo': 'protegido'})
        messages.error(request, 'Registro protegido (servidor de nomes) não pode ser removido.')
        return _voltar()
    lista = [r for r in dns.registros(alvo.zona) if r['id'] != alvo.id]
    tarefa, erro = _executar(request, alvo.zona, lista, 'remover_registro', {'antes': antes})
    _mensagem(request, tarefa, erro)
    return _voltar(tarefa=tarefa)


@require_POST
@papel_requerido(*ADMIN)
def dns_restaurar(request, vid):
    v = get_object_or_404(DnsVersao, pk=vid, situacao='aplicada')
    tarefa, erro = _executar(request, v.zona, v.registros, 'restaurar_versao',
                             {'zona': v.zona, 'versao_restaurada': v.serial})
    _mensagem(request, tarefa, erro)
    return _voltar('versoes', tarefa)


@papel_requerido(*LEITURA)
def api_dns_estado(request):
    e = dns.estado()
    esperado = {z: DnsVersao.objects.filter(zona=z, situacao='aplicada').order_by('-serial')
                .values_list('serial', flat=True).first() for z in dns.ZONAS}
    t = Tarefa.objects.filter(recurso='dns').first()
    return JsonResponse({
        'coletado_em': timezone.localtime().strftime('%H:%M:%S'),
        'origem': 'systemctl + dig @127.0.0.1 no servidor, via SSH',
        'ativo': e['ativo'], 'servido': e['serial'], 'esperado': esperado, 'erro': e.get('erro'),
        'tarefa': t and {'id': str(t.id), 'acao': t.acao, 'estado': t.get_estado_display(), 'codigo': t.estado}})


@papel_requerido(*LEITURA)
def api_tarefa(request, tid):
    t = get_object_or_404(Tarefa, pk=tid)
    if t.usuario_id != request.user.id and not _eh_admin(request.user):
        auditoria.registrar(request, 'tarefa', 'consultar', 'negado', {'tarefa': str(tid)})
        return JsonResponse({'erro': 'não autorizado'}, status=403)
    return JsonResponse({'id': str(t.id), 'recurso': t.recurso, 'acao': t.acao, 'estado': t.estado,
                         'estado_texto': t.get_estado_display(), 'duracao_ms': t.duracao_ms,
                         'resultado': t.resultado[-1000:]})
