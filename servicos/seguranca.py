"""Seguranca do console: limite de tentativas de login, expiracao de sessao e auditoria de sessao."""
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.contrib.auth.views import LoginView
from django.dispatch import receiver
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from .auditoria import perfil_de, registrar
from .models import AuditoriaEvento


def falhas_recentes(usuario):
    desde = timezone.now() - timedelta(seconds=settings.LOGIN_JANELA_S)
    eventos = AuditoriaEvento.objects.filter(recurso='sessao', acao='login', resultado='falha', instante__gte=desde)
    return sum(1 for d in eventos.values_list('detalhes', flat=True) if (d or {}).get('usuario_informado') == usuario)


@receiver(user_login_failed)
def _login_falhou(sender, credentials, request=None, **kwargs):
    registrar(request, 'sessao', 'login', 'falha', {'usuario_informado': str(credentials.get('username', ''))[:150]})


@receiver(user_logged_in)
def _login_ok(sender, request, user, **kwargs):
    agora = int(time.time())
    request.session['inicio'] = agora
    request.session['ultimo'] = agora
    if not getattr(getattr(request, 'user', None), 'is_authenticated', False):
        request.user = user
    registrar(request, 'sessao', 'login', 'sucesso')


@receiver(user_logged_out)
def _logout(sender, request, user, **kwargs):
    if user is not None:
        registrar(request, 'sessao', 'logout', 'sucesso', usuario=user.username)


class LoginLimitado(LoginView):
    def post(self, request, *args, **kwargs):
        nome = request.POST.get('username', '')[:150]
        if falhas_recentes(nome) >= settings.LOGIN_MAX_FALHAS:
            registrar(request, 'sessao', 'login', 'recusado', {'usuario_informado': nome, 'motivo': 'limite de tentativas'})
            contexto = self.get_context_data(form=self.get_form_class()(request), bloqueado=True)
            return self.render_to_response(contexto, status=429)
        return super().post(request, *args, **kwargs)


class SessaoMiddleware:
    """Expiracao por inatividade e absoluta. O polling (/api/) nao renova a atividade."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = getattr(request, 'user', None)
        if u is not None and u.is_authenticated:
            agora = int(time.time())
            inicio = request.session.setdefault('inicio', agora)
            ultimo = request.session.get('ultimo', agora)
            motivo = ('absoluta' if agora - inicio > settings.SESSAO_ABSOLUTA_S else
                      'inatividade' if agora - ultimo > settings.SESSAO_INATIVIDADE_S else None)
            if motivo:
                registrar(request, 'sessao', 'expirada', 'sucesso', {'motivo': motivo, 'metodo': request.method,
                          'caminho': request.path[:200], 'acao_pendente_executada': False})
                logout(request)
                return redirect(reverse('login') + '?next=' + (request.path if request.method == 'GET' else '/'))
            if not request.path.startswith('/api/'):
                request.session['ultimo'] = agora
        return self.get_response(request)


def contexto(request):
    u = getattr(request, 'user', None)
    return {'perfil_atual': perfil_de(u) if u is not None and u.is_authenticated else ''}
