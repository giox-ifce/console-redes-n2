import re
import time
import uuid

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import auditoria, lab, remoto, vpn
from .models import Tarefa, VpnPar, VpnVersao
from .permissoes import ADMIN, ESCRITA, LEITURA, papel_requerido, pode_escrever

SERVIDOR = '192.168.100.10 (nobo)'
IDEM = re.compile(r'^[0-9a-f]{32}$')


def _admin(u):
    return u.is_superuser or u.groups.filter(name='administrador').exists()


def _voltar(aba='pares', tarefa=None):
    return redirect(reverse('vpn') + f'?aba={aba}' + (f'&tarefa={tarefa.id}' if tarefa else ''))


def _executar(request, pares, origem, detalhes):
    chave = request.POST.get('idem', '')
    if not IDEM.match(chave):
        return None, 'Formulário inválido ou expirado; recarregue a página.'
    try:
        tarefa, executou = vpn.aplicar(request.user, pares, origem, chave)
    except vpn.Ocupado:
        auditoria.registrar(request, 'vpn', origem, 'recusado', {**detalhes, 'motivo': 'operacao VPN pendente'})
        return None, 'Há outra operação de VPN em andamento ou com resultado desconhecido. Aguarde a reconciliação.'
    except vpn.ErroValidacao as e:
        auditoria.registrar(request, 'vpn', origem, 'recusado', {**detalhes, 'motivo': str(e)})
        return None, f'Recusado pela validação: {e} Nada foi alterado.'
    if executou:
        res = {'concluida': 'sucesso', 'falha': 'falha', 'desconhecido': 'desconhecido'}.get(tarefa.estado, tarefa.estado)
        auditoria.registrar(request, 'vpn', origem, res, {**detalhes, 'tarefa': str(tarefa.id)}, correlacao=tarefa.id)
    return tarefa, None


def _mensagem(request, tarefa, erro):
    if erro:
        messages.error(request, erro)
    elif tarefa.estado == 'concluida':
        messages.success(request, 'Concluído: configuração validada, aplicada sem derrubar o túnel e confirmada pelo wg show.')
    elif tarefa.estado == 'desconhecido':
        messages.warning(request, 'Resultado desconhecido (tempo esgotado). O console reconcilia antes de nova alteração.')
    else:
        messages.error(request, 'Falha: alteração não aplicada; a configuração válida foi mantida. ' + tarefa.resultado[-300:])


@papel_requerido(*LEITURA)
def vpn_view(request):
    vpn.reconciliar()
    aba = request.GET.get('aba', 'resumo')
    if aba not in ('resumo', 'pares', 'config', 'logs'):
        aba = 'resumo'
    ctx = {'aba': aba, 'servidor': SERVIDOR, 'endpoint': vpn.ENDPOINT, 'tunel': str(vpn.TUNEL), 'sede': vpn.REDE_SEDE,
           'pode_escrever': pode_escrever(request.user), 'pode_admin': _admin(request.user), 'idem': uuid.uuid4().hex}
    tid = request.GET.get('tarefa')
    if tid:
        try:
            ctx['tarefa'] = Tarefa.objects.filter(pk=uuid.UUID(tid), recurso='vpn').first()
        except ValueError:
            pass
    if aba == 'pares':
        ctx['pares'] = VpnPar.objects.filter(ativo=True).select_related('criado_por')
        ctx['revogados'] = VpnPar.objects.filter(ativo=False).exclude(revogado_em=None).order_by('-revogado_em')[:15]
    elif aba == 'config':
        versoes = list(VpnVersao.objects.select_related('usuario')[:30])
        atual = VpnVersao.objects.filter(situacao='aplicada').order_by('-numero').first()
        for v in versoes:
            v.atual = atual is not None and v.pk == atual.pk
        ctx.update({'versoes': versoes, 'atual': atual, 'tarefas': Tarefa.objects.filter(recurso='vpn').select_related('usuario')[:15]})
        try:
            ctx['aplicada'] = vpn.ler()
        except (remoto.TimeoutRemoto, remoto.ErroConexao):
            ctx['aplicada_erro'] = 'Configuração indisponível: sem comunicação com o servidor.'
    elif aba == 'logs':
        q, tipo = request.GET.get('q', '').strip()[:80], request.GET.get('tipo', 'servico')
        tipo = tipo if tipo in ('servico', 'bloqueios') else 'servico'
        ctx.update({'q': q, 'tipo': tipo})
        try:
            linhas = vpn.logs(tipo, 200)
            if q:
                linhas = [l for l in linhas if q.lower() in l.lower()]
            ctx['pagina'] = Paginator(list(reversed(linhas)), 25).get_page(request.GET.get('p'))
        except (remoto.TimeoutRemoto, remoto.ErroConexao):
            ctx['logs_erro'] = 'Logs indisponíveis: sem comunicação com o servidor.'
    auditoria.registrar(request, 'vpn', 'consultar_' + aba, 'sucesso')
    return render(request, 'servicos/vpn.html', ctx)


@require_POST
@papel_requerido(*ESCRITA)
def vpn_criar(request):
    dados = {k: request.POST.get(k, '')[:200] for k in ('nome', 'redes')}
    try:
        nome, redes = vpn.normalizar(dados)
        if VpnPar.objects.filter(nome=nome).exists():
            raise vpn.ErroValidacao(f'Já existe um par chamado "{nome}" (ativo ou revogado).')
        pares = vpn.pares_ativos()
        vpn.verificar(pares + [{'nome': nome, 'chave_publica': '-', 'ip_tunel': '-', 'redes': redes}])
        ip = vpn.proximo_ip()
    except vpn.ErroValidacao as e:
        auditoria.registrar(request, 'vpn', 'criar_par', 'recusado', {'motivo': str(e), 'entrada': dados})
        messages.error(request, f'Recusado pela validação: {e} Nada foi alterado.')
        return _voltar()
    privada, publica = vpn.gerar_chaves()
    novo = VpnPar.objects.create(nome=nome, chave_publica=publica, ip_tunel=ip, redes=redes, keepalive=vpn.KEEPALIVE,
                                 chave_privada_cifrada=lab.cifrar(privada), ativo=False, criado_por=request.user)
    del privada
    tarefa, erro = _executar(request, pares + [vpn.dic(novo)], 'criar_par',
                             {'par': nome, 'ip_tunel': ip, 'redes': redes, 'chave_publica': publica})
    if tarefa is None or tarefa.estado == 'falha':
        novo.delete()
    _mensagem(request, tarefa, erro)
    if tarefa is not None and tarefa.estado == 'concluida':
        messages.info(request, f'Par "{nome}" criado com IP {ip}. Baixe a configuração agora: a chave privada é entregue uma única vez.')
    return _voltar(tarefa=tarefa)


@require_POST
@papel_requerido(*ESCRITA)
def vpn_revogar(request, pid):
    par = get_object_or_404(VpnPar, pk=pid, ativo=True)
    pares = [p for p in vpn.pares_ativos() if p['chave_publica'] != par.chave_publica]
    tarefa, erro = _executar(request, pares, 'revogar_par', {'par': par.nome, 'ip_tunel': par.ip_tunel})
    _mensagem(request, tarefa, erro)
    return _voltar(tarefa=tarefa)


@require_POST
@papel_requerido(*ADMIN)
def vpn_restaurar(request, vid):
    v = get_object_or_404(VpnVersao, pk=vid, situacao='aplicada')
    tarefa, erro = _executar(request, v.pares, 'restaurar_versao', {'versao_restaurada': v.numero})
    _mensagem(request, tarefa, erro)
    return _voltar('config', tarefa)


@papel_requerido(*ESCRITA)
def vpn_baixar(request, pid):
    par = get_object_or_404(VpnPar, pk=pid)
    if par.criado_por_id != request.user.id:
        auditoria.registrar(request, 'vpn', 'baixar_configuracao', 'negado', {'par': par.nome})
        return HttpResponseForbidden('Não autorizado: somente quem criou o par recebe a configuração.')
    if not par.ativo or not par.chave_privada_cifrada:
        auditoria.registrar(request, 'vpn', 'baixar_configuracao', 'recusado', {'par': par.nome, 'motivo': 'ja entregue ou inativo'})
        messages.error(request, 'Configuração indisponível: já foi entregue (download único) ou o par não está ativo. Revogue e crie outro par.')
        return _voltar()
    e = vpn.estado()
    if not e.get('chave_publica'):
        messages.error(request, 'Servidor VPN indisponível; tente novamente.')
        return _voltar()
    texto = vpn.configuracao_cliente(par, lab.decifrar(par.chave_privada_cifrada), e['chave_publica'])
    par.chave_privada_cifrada, par.baixado_em = '', timezone.now()
    par.save(update_fields=['chave_privada_cifrada', 'baixado_em'])
    auditoria.registrar(request, 'vpn', 'baixar_configuracao', 'sucesso', {'par': par.nome, 'ip_tunel': par.ip_tunel})
    resp = HttpResponse(texto, content_type='text/plain; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{par.nome}.conf"'
    resp['Cache-Control'] = 'no-store'
    return resp


@papel_requerido(*LEITURA)
def api_vpn_estado(request):
    e = vpn.estado()
    nomes = {p.chave_publica: p for p in VpnPar.objects.filter(ativo=True)}
    atual = VpnVersao.objects.filter(situacao='aplicada').order_by('-numero').first()
    pares = []
    for p in e['pares']:
        reg = nomes.get(p['chave_publica'])
        pares.append({**p, 'nome': reg.nome if reg else '(fora do console)', 'ip_tunel': reg.ip_tunel if reg else '', 'id': reg.id if reg else None})
    return JsonResponse({'coletado_em': timezone.localtime().strftime('%H:%M:%S'), 'agora': int(time.time()),
                         'origem': 'wg show + systemctl + nft no servidor, via SSH', 'ativo': e['ativo'], 'politica': e['politica'],
                         'porta': e['porta'], 'chave_publica': e['chave_publica'], 'versao': atual.numero if atual else None,
                         'sincronizado': bool(e['sha256'] and (e['sha256'] == (atual.sha256 if atual else vpn.sha('')))),
                         'pares': pares, 'erro': e.get('erro')})
