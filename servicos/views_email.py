from email.utils import parseaddr
from urllib.parse import urlencode
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import render, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from . import mail
from .permissoes import papel_requerido, LEITURA, ESCRITA, pode_escrever
from .views import _op

def _conta(request):
    permitidas = mail.permitidas(request.user)
    conta = request.GET.get('conta') or request.POST.get('conta') or (permitidas[0] if permitidas else '')
    if conta not in permitidas:
        raise PermissionDenied
    return conta, permitidas

def _pasta(request):
    return 'sent' if request.GET.get('pasta') == 'sent' else 'inbox'

@papel_requerido(*LEITURA)
def correio(request):
    conta, permitidas = _conta(request)
    pasta = _pasta(request)
    ctx = {'conta': conta, 'contas': permitidas, 'pasta': pasta,
           'para': request.GET.get('para', ''), 'assunto': request.GET.get('assunto', ''),
           'pode_escrever': pode_escrever(request.user)}
    try:
        ctx['mensagens'] = mail.listar(conta, pasta)
    except Exception as e:
        ctx['erro'] = 'Falha ao consultar o IMAP (%s).' % type(e).__name__
    return render(request, 'servicos/email.html', ctx)

@papel_requerido(*ESCRITA)
@require_POST
def email_enviar(request):
    conta, _ = _conta(request)
    para = request.POST.get('para', '').strip()
    assunto = request.POST.get('assunto', '').strip()[:150]
    corpo = request.POST.get('corpo', '')[:5000]
    volta = reverse('email') + '?' + urlencode({'conta': conta})
    if (not mail.ADDR.match(para) or not para.endswith('@' + settings.MAIL_DOMAIN)
            or not assunto or '\n' in assunto or '\r' in assunto):
        messages.error(request, 'Destinatário (@%s) ou assunto inválido.' % settings.MAIL_DOMAIN)
        return redirect(volta)
    r = mail.enviar(conta, para, assunto, corpo)
    if not r['smtp']:
        _op(request, 'E-mail para ' + para, 'falha')
        messages.error(request, 'Falha no ENVIO (SMTP: %s). Nada foi enviado.' % r['erro_smtp'])
    elif r['sent']:
        _op(request, 'E-mail para ' + para, 'concluída')
        messages.success(request, 'Aceita pelo SMTP e cópia salva em Enviados.')
    else:
        _op(request, 'E-mail para ' + para, 'concluída com ressalva')
        messages.warning(request, 'Mensagem ACEITA pelo SMTP, mas falhou ao salvar em Enviados (%s). Não reenvie.' % r['erro_sent'])
    return redirect(volta)

@papel_requerido(*LEITURA)
def email_ler(request, uid):
    if not uid.isdigit():
        raise Http404
    conta, _ = _conta(request)
    pasta = _pasta(request)
    voltar = reverse('email') + '?' + urlencode({'conta': conta, 'pasta': pasta})
    try:
        m = mail.ler(conta, pasta, uid)
    except Exception as e:
        messages.error(request, 'Falha ao abrir a mensagem (%s).' % type(e).__name__)
        return redirect(voltar)
    resp = reverse('email') + '?' + urlencode({'conta': conta, 'para': parseaddr(m['de'])[1],
                                              'assunto': 'Re: ' + m['assunto']})
    return render(request, 'servicos/email_ler.html',
                  {'m': m, 'resp': resp, 'voltar': voltar, 'pasta': pasta,
                   'pode_escrever': pode_escrever(request.user)})
