from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

LEITURA = ('leitor', 'operador', 'administrador')
ESCRITA = ('operador', 'administrador')
ADMIN = ('administrador',)

def papel_requerido(*papeis):
    def deco(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            u = request.user
            if u.is_superuser or u.groups.filter(name__in=papeis).exists():
                return view(request, *args, **kwargs)
            from .auditoria import registrar
            rm = getattr(request, 'resolver_match', None)
            registrar(request, 'acesso', (rm.url_name if rm else '') or request.path[:60], 'negado',
                      {'metodo': request.method, 'caminho': request.path[:200]})
            raise PermissionDenied
        return wrapper
    return deco

def pode_escrever(u):
    return u.is_superuser or u.groups.filter(name__in=ESCRITA).exists()
