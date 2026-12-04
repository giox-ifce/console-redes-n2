from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

LEITURA = ('leitor', 'operador', 'administrador')
ESCRITA = ('operador', 'administrador')
ADMIN = ('administrador',)


def eh_admin(u):
    return u.is_superuser or u.groups.filter(name='administrador').exists()


def no_escopo(u, servidor):
    if eh_admin(u):
        return True
    from .models import Servidor
    return Servidor.objects.filter(nome=servidor, operadores=u).exists()


def papel_requerido(*papeis, servidor=None):
    """Verifica perfil e, nas acoes de impacto, o servidor atribuido ao operador. servidor='*' dispensa o escopo."""
    alvo = None if servidor == '*' or 'leitor' in papeis else (servidor or 'nobo')

    def deco(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            u = request.user
            ok, motivo = u.is_superuser or u.groups.filter(name__in=papeis).exists(), 'perfil sem permissão'
            if ok and alvo and not no_escopo(u, alvo):
                ok, motivo = False, f'fora do escopo do servidor {alvo}'
            if ok:
                return view(request, *args, **kwargs)
            from .auditoria import registrar
            rm = getattr(request, 'resolver_match', None)
            registrar(request, 'acesso', (rm.url_name if rm else '') or request.path[:60], 'negado',
                      {'metodo': request.method, 'caminho': request.path[:200], 'motivo': motivo})
            raise PermissionDenied
        return wrapper
    return deco


def pode_escrever(u):
    return u.is_superuser or u.groups.filter(name__in=ESCRITA).exists()
