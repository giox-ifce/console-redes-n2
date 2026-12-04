import re
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.models import Group, User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import redirect, render

from . import auditoria
from .models import AuditoriaEvento, Servidor
from .permissoes import ADMIN, ESCRITA, eh_admin, papel_requerido

PERFIS = ('administrador', 'operador', 'leitor')
NOME = re.compile(r'^[a-z][a-z0-9._-]{2,29}$')
RESULTADOS = ('sucesso', 'falha', 'recusado', 'negado', 'desconhecido')


@papel_requerido(*ESCRITA, servidor='*')
def auditoria_view(request):
    escopo = 'global' if eh_admin(request.user) else 'proprias'
    qs = AuditoriaEvento.objects.all() if escopo == 'global' else AuditoriaEvento.objects.filter(usuario=request.user.username)
    f = {k: request.GET.get(k, '').strip()[:60] for k in ('usuario', 'recurso', 'resultado', 'q')}
    if f['usuario'] and escopo == 'global':
        qs = qs.filter(usuario__icontains=f['usuario'])
    if f['recurso']:
        qs = qs.filter(recurso=f['recurso'])
    if f['resultado'] in RESULTADOS:
        qs = qs.filter(resultado=f['resultado'])
    if f['q']:
        qs = qs.filter(acao__icontains=f['q'])
    pagina = Paginator(qs.order_by('-instante'), 25).get_page(request.GET.get('p'))
    auditoria.registrar(request, 'auditoria', 'consultar', 'sucesso', {'escopo': escopo, 'filtros': {k: v for k, v in f.items() if v}})
    recursos = AuditoriaEvento.objects.order_by('recurso').values_list('recurso', flat=True).distinct()
    return render(request, 'servicos/auditoria.html', {'pagina': pagina, 'escopo': escopo, 'f': f, 'recursos': recursos,
                  'resultados': RESULTADOS, 'qs': urlencode({k: v for k, v in f.items() if v})})


def _perfil(u):
    return 'administrador' if u.is_superuser else next((g for g in PERFIS if u.groups.filter(name=g).exists()), '')


@papel_requerido(*ADMIN)
def usuarios_view(request):
    servidores = list(Servidor.objects.all())
    if request.method == 'POST':
        acao, perfil = request.POST.get('acao', ''), request.POST.get('perfil', '')
        escolhidos = [s for s in servidores if s.nome in set(request.POST.getlist('servidores'))]
        try:
            if perfil not in PERFIS:
                raise ValidationError('Perfil inválido.')
            if acao == 'criar':
                nome, senha = request.POST.get('username', '').strip().lower(), request.POST.get('senha', '')
                if not NOME.match(nome):
                    raise ValidationError('Nome inválido (3 a 30: minúsculas, dígitos, ponto, hífen ou sublinhado).')
                if User.objects.filter(username=nome).exists():
                    raise ValidationError('Usuário já existe.')
                validate_password(senha, user=User(username=nome))
                u, antes = User.objects.create_user(nome, password=senha), None
            elif acao == 'alterar':
                u = User.objects.get(pk=int(request.POST.get('id', '0')))
                antes = {'perfil': _perfil(u), 'ativo': u.is_active, 'servidores': sorted(s.nome for s in u.servidores.all())}
                ativo = request.POST.get('ativo') == 'on'
                if u == request.user and (perfil != 'administrador' or not ativo):
                    raise ValidationError('Você não pode remover o próprio perfil de administrador nem se desativar.')
                if u.is_superuser and perfil != 'administrador':
                    raise ValidationError('O superusuário permanece administrador.')
                u.is_active = ativo
                u.save(update_fields=['is_active'])
            else:
                raise ValidationError('Ação inválida.')
        except (ValidationError, ValueError, User.DoesNotExist) as e:
            msg = ' '.join(e.messages) if isinstance(e, ValidationError) else 'Requisição inválida.'
            auditoria.registrar(request, 'usuarios', acao or 'desconhecida', 'recusado', {'motivo': msg})
            messages.error(request, f'Recusado: {msg}')
            return redirect('usuarios')
        u.groups.set([Group.objects.get_or_create(name=perfil)[0]])
        u.servidores.set(escolhidos if perfil == 'operador' else [])
        depois = {'perfil': perfil, 'ativo': u.is_active, 'servidores': sorted(s.nome for s in u.servidores.all())}
        auditoria.registrar(request, 'usuarios', acao + '_usuario', 'sucesso', {'usuario_alvo': u.username, 'antes': antes, 'depois': depois})
        messages.success(request, f'Usuário {u.username}: {acao} concluído.')
        return redirect('usuarios')
    usuarios = list(User.objects.order_by('username').prefetch_related('servidores', 'groups'))
    for u in usuarios:
        u.perfil, u.srv = _perfil(u), {s.nome for s in u.servidores.all()}
    auditoria.registrar(request, 'usuarios', 'consultar', 'sucesso')
    return render(request, 'servicos/usuarios.html', {'usuarios': usuarios, 'servidores': servidores, 'perfis': PERFIS})
