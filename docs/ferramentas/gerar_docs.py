"""Gera docs/gerado/*.md a partir do codigo (rotas + permissoes, modelo de dados, lista de testes).
Uso:  ~/venv/bin/python manage.py shell -c "exec(open('docs/ferramentas/gerar_docs.py').read())"
"""
import inspect
import pathlib
import re

from django.apps import apps
from django.urls import URLPattern, URLResolver, get_resolver

from servicos import permissoes as P

RAIZ = pathlib.Path('.')
SAIDA = RAIZ / 'docs' / 'gerado'
SAIDA.mkdir(parents=True, exist_ok=True)

# ---------- decoradores de cada view (lidos do fonte) ----------
DECOR = {}
for arq in sorted((RAIZ / 'servicos').glob('views*.py')):
    pend = []
    for linha in arq.read_text(encoding='utf-8').splitlines():
        s = linha.strip()
        if s.startswith('@'):
            pend.append(s)
        else:
            m = re.match(r'(?:async\s+)?def\s+(\w+)|class\s+(\w+)', s)
            if m:
                DECOR[(arq.stem, m.group(1) or m.group(2))] = pend
            if s and not s.startswith('#'):
                pend = []


def grupos(txt):
    for nome in ('ADMIN', 'ESCRITA', 'LEITURA'):
        if f'*{nome}' in txt:
            return f"{nome} = {', '.join(getattr(P, nome))}"
    m = re.search(r"papel_requerido\(([^)]*)\)", txt)
    return m.group(1) if m else ''


def percorrer(padroes, prefixo=''):
    for p in padroes:
        if isinstance(p, URLResolver):
            yield from percorrer(p.url_patterns, prefixo + str(p.pattern))
        elif isinstance(p, URLPattern):
            yield prefixo + str(p.pattern), p.name or '', p.callback


linhas = ['# Rotas e permissões (gerado do código)', '',
          'Gerado por `docs/ferramentas/gerar_docs.py`. Não editar à mão.', '',
          '| Caminho | Nome | View | Método | Perfis exigidos | Escopo de servidor |', '|---|---|---|---|---|---|']
for caminho, nome, cb in percorrer(get_resolver().url_patterns):
    cb = inspect.unwrap(cb)
    mod = getattr(cb, '__module__', '')
    if not mod.startswith('servicos') and nome != 'login':
        continue
    vista = getattr(cb, 'view_class', cb).__name__
    dec = DECOR.get((mod.rsplit('.', 1)[-1], vista), [])
    texto = ' '.join(dec)
    metodo = 'POST' if 'require_POST' in texto else 'GET/POST' if 'Login' in vista else 'GET'
    perfil = grupos(texto) or ('público (formulário de login)' if nome == 'login' else '—')
    m = re.search(r"servidor=['\"]([^'\"]+)", texto)
    escopo = m.group(1) if m else ('—' if 'LEITURA' in perfil or perfil.startswith('pú') else 'nobo (padrão)')
    if perfil.startswith('ADMIN'):
        escopo = '— (administrador: todos)'
    if escopo == '*':
        escopo = 'todos (sem restrição de escopo)'
    linhas.append(f'| `/{caminho}` | {nome} | `{mod}.{vista}` | {metodo} | {perfil} | {escopo} |')
(SAIDA / 'rotas-e-permissoes.md').write_text('\n'.join(linhas) + '\n', encoding='utf-8')

# ---------- modelo de dados ----------
linhas = ['# Modelo de dados (gerado do código)', '', 'Gerado por `docs/ferramentas/gerar_docs.py`. Não editar à mão.', '']
for modelo in apps.get_app_config('servicos').get_models():
    linhas += [f'## {modelo.__name__}', '']
    doc = (modelo.__doc__ or '').strip()
    if doc and not doc.startswith(modelo.__name__ + '('):
        linhas += [doc, '']
    linhas += ['| Campo | Tipo | Nulo | Único | Relação / opções |', '|---|---|:-:|:-:|---|']
    for f in modelo._meta.get_fields():
        if f.auto_created and not f.concrete:
            continue
        rel = ''
        if f.is_relation and f.related_model:
            rel = f'→ {f.related_model.__name__}'
        elif getattr(f, 'choices', None):
            rel = ', '.join(str(c[0]) for c in f.choices)
        linhas.append(f"| {f.name} | {f.get_internal_type()} | {'sim' if getattr(f, 'null', False) else ''} | "
                      f"{'sim' if getattr(f, 'unique', False) else ''} | {rel} |")
    linhas.append('')
(SAIDA / 'modelo-dados.md').write_text('\n'.join(linhas), encoding='utf-8')

# ---------- testes ----------
linhas = ['# Testes automatizados (gerado do código)', '', 'Gerado por `docs/ferramentas/gerar_docs.py`.', '']
total = 0
for arq in sorted((RAIZ / 'servicos').glob('tests*.py')):
    nomes = re.findall(r'^\s+def (test_\w+)', arq.read_text(encoding='utf-8'), re.M)
    total += len(nomes)
    linhas += [f'## {arq.name} ({len(nomes)})', ''] + [f'- `{n}`' for n in nomes] + ['']
linhas.insert(3, f'Total de métodos de teste: **{total}**.\n')
(SAIDA / 'testes.md').write_text('\n'.join(linhas), encoding='utf-8')
print('gerado:', sorted(p.name for p in SAIDA.glob('*.md')), '| testes:', total)
