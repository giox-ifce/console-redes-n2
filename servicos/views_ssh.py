from django.conf import settings
from django.contrib import messages
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST
from . import ssh
from .models import AlteracaoHostname
from .permissoes import ADMIN, papel_requerido, LEITURA, ESCRITA, pode_escrever
from .views import _op

@papel_requerido(*LEITURA)
def ssh_view(request):
    ctx = {'host': settings.SSH_HOST, 'pode_escrever': pode_escrever(request.user),
           'pendente': AlteracaoHostname.objects.filter(restaurado=False).order_by('-criado').first(),
           'hist': AlteracaoHostname.objects.order_by('-criado')[:5]}
    try:
        ctx['info'] = ssh.info()
    except Exception as e:
        ctx['erro'] = 'Falha na conexão SSH (%s).' % type(e).__name__
    return render(request, 'servicos/ssh.html', ctx)

@papel_requerido(*ADMIN)
@require_POST
def ssh_alterar(request):
    nome = request.POST.get('nome', '').strip().lower()
    if not ssh.NOME.match(nome):
        messages.error(request, 'Nome inválido: use minúsculas, números e hífen (até 40).')
        return redirect('ssh')
    if AlteracaoHostname.objects.filter(restaurado=False).exists():
        messages.error(request, 'Já existe uma alteração pendente. Restaure antes.')
        return redirect('ssh')
    try:
        original = ssh.hostname()
        if not ssh.NOME.match(original):
            raise ValueError('original')
        reg = AlteracaoHostname.objects.create(usuario=request.user.username, original=original, novo=nome)
        if ssh.definir_hostname(nome):
            _op(request, 'SSH: hostname -> ' + nome, 'concluída')
            messages.success(request, 'Nome alterado de %s para %s (confirmado).' % (original, nome))
        else:
            reg.delete()
            _op(request, 'SSH: hostname -> ' + nome, 'falha')
            messages.error(request, 'A alteração não foi confirmada no servidor.')
    except Exception as e:
        _op(request, 'SSH: hostname -> ' + nome, 'falha')
        messages.error(request, 'Falha na operação SSH (%s).' % type(e).__name__)
    return redirect('ssh')

@papel_requerido(*ADMIN)
@require_POST
def ssh_restaurar(request):
    reg = AlteracaoHostname.objects.filter(restaurado=False).order_by('-criado').first()
    if not reg:
        messages.error(request, 'Nada a restaurar.')
        return redirect('ssh')
    try:
        if ssh.definir_hostname(reg.original):
            reg.restaurado = True; reg.save()
            _op(request, 'SSH: restaurar ' + reg.original, 'concluída')
            messages.success(request, 'Nome restaurado para %s (confirmado).' % reg.original)
        else:
            _op(request, 'SSH: restaurar ' + reg.original, 'falha')
            messages.error(request, 'A restauração não foi confirmada. Original: %s' % reg.original)
    except Exception as e:
        messages.error(request, 'Falha na operação SSH (%s). Original: %s' % (type(e).__name__, reg.original))
    return redirect('ssh')

@papel_requerido(*LEITURA)
def logs(request):
    servico = request.GET.get('servico', 'apache2')
    if servico not in ssh.LOGS:
        servico = 'apache2'
    try:
        n = max(10, min(int(request.GET.get('n', 50)), 200))
    except ValueError:
        n = 50
    q = request.GET.get('q', '')[:50]
    ctx = {'servicos': list(ssh.LOGS), 'servico': servico, 'n': n, 'q': q}
    try:
        rc, out, _ = ssh.executar(ssh.LOGS[servico](n))
        if rc != 0:
            ctx['erro'] = 'A consulta retornou erro (código %s).' % rc
        linhas = [l for l in out.splitlines() if q.lower() in l.lower()]
        ctx['linhas'] = '\n'.join(linhas) or '(nenhuma linha encontrada)'
    except Exception as e:
        ctx['erro'] = 'Falha ao consultar o servidor (%s).' % type(e).__name__
    return render(request, 'servicos/logs.html', ctx)
