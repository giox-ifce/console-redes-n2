"""Registro de auditoria com sanitizacao (sem senhas, tokens, chaves ou corpos de mensagem)."""
import uuid

from .models import AuditoriaEvento

SENSIVEIS = ('senha', 'pass', 'token', 'secret', 'privada', 'private', 'corpo', 'body')
ORDEM = ('administrador', 'operador', 'leitor')


def perfil_de(u):
    if u is None or not u.is_authenticated:
        return 'anonimo'
    if u.is_superuser:
        return 'administrador'
    nomes = set(u.groups.values_list('name', flat=True))
    return next((p for p in ORDEM if p in nomes), 'sem-perfil')


def sanitizar(v, prof=0):
    if prof > 4:
        return '<truncado>'
    if isinstance(v, dict):
        return {str(k)[:60]: ('<omitido>' if any(s in str(k).lower() for s in SENSIVEIS) else sanitizar(x, prof + 1))
                for k, x in list(v.items())[:40]}
    if isinstance(v, (list, tuple)):
        return [sanitizar(x, prof + 1) for x in list(v)[:100]]
    if isinstance(v, str):
        return v[:500]
    if v is None or isinstance(v, (int, float, bool)):
        return v
    return str(v)[:500]


def registrar(request, recurso, acao, resultado, detalhes=None, correlacao=None, usuario=None):
    u = getattr(request, 'user', None)
    nome = usuario or (u.username if u is not None and u.is_authenticated else 'anonimo')
    AuditoriaEvento.objects.create(
        usuario=nome[:150], perfil=perfil_de(u), recurso=str(recurso)[:60], acao=str(acao)[:60],
        resultado=str(resultado)[:20], correlacao=correlacao or uuid.uuid4(),
        detalhes=sanitizar(detalhes or {}),
        origem_ip=request.META.get('REMOTE_ADDR') if request is not None else None)
