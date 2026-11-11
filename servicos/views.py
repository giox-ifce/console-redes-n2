import hashlib, io, re, time
from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect
from django.utils.text import get_valid_filename
from django.views.decorators.http import require_POST
from . import coleta, integracao
from .permissoes import papel_requerido, LEITURA, ESCRITA

def _op(request, descr, situacao):
    ops = request.session.get('ops', [])
    ops.insert(0, {'t': time.strftime('%H:%M:%S'), 'op': descr, 'st': situacao})
    request.session['ops'] = ops[:10]

@papel_requerido(*LEITURA)
def index(request):
    return render(request, 'servicos/visao_geral.html')

@papel_requerido(*LEITURA)
def api_metricas(request):
    atual = coleta.coletar()
    return JsonResponse({'atual': atual, 'historico': list(coleta.historico)})

@papel_requerido(*LEITURA)
def api_servicos(request):
    return JsonResponse({'ts': time.time(), 'servicos': [
        {'nome': n, 'unidade': u, 'porta': p, 'estado': coleta.estado_servico(u)}
        for n, u, p in coleta.SERVICOS]})

@papel_requerido(*LEITURA)
def api_http(request):
    return JsonResponse(integracao.teste_http())

@papel_requerido(*LEITURA)
def arquivos(request):
    ctx = {'site': settings.SITE_URL, 'ops': request.session.get('ops', []),
           'resultado': request.session.pop('ultimo_envio', None)}
    try:
        ctx['arquivos'] = integracao.ftp_lista()
    except Exception as e:
        ctx['erro'] = 'Falha ao consultar o FTP (%s).' % type(e).__name__
    return render(request, 'servicos/arquivos.html', ctx)

@papel_requerido(*ESCRITA)
@require_POST
def arquivos_upload(request):
    up = request.FILES.get('arquivo')
    if not up:
        messages.error(request, 'Selecione um arquivo.')
        return redirect('arquivos')
    nome = get_valid_filename(up.name)
    ext = ('.' + nome.rsplit('.', 1)[-1].lower()) if '.' in nome else ''
    if not re.fullmatch(r'[\w.-]{1,80}', nome) or ext not in settings.UPLOAD_EXT:
        messages.error(request, 'Nome ou tipo de arquivo não permitido.')
        return redirect('arquivos')
    if up.size > settings.UPLOAD_MAX:
        messages.error(request, 'Arquivo maior que o limite permitido.')
        return redirect('arquivos')
    dados = up.read()
    h_orig = hashlib.sha256(dados).hexdigest()
    try:
        integracao.ftp_enviar(nome, io.BytesIO(dados))
        h_ftp = integracao.sha(integracao.ftp_baixar(nome))
        h_http = integracao.sha(integracao.http_baixar(nome))
    except Exception as e:
        _op(request, 'Upload FTP ' + nome, 'falha')
        messages.error(request, 'Falha na transferência (%s).' % type(e).__name__)
        return redirect('arquivos')
    _op(request, 'Upload FTP ' + nome, 'concluída')
    request.session['ultimo_envio'] = {'nome': nome, 'tam': up.size, 'orig': h_orig,
        'ftp': h_ftp, 'http': h_http, 'ok': h_orig == h_ftp,
        'http_ok': (h_orig == h_http) if h_http else None}
    messages.success(request, 'Arquivo enviado: ' + nome)
    return redirect('arquivos')

@papel_requerido(*LEITURA)
def arquivos_download(request, nome):
    try:
        dados = integracao.ftp_baixar(nome)
    except Exception:
        messages.error(request, 'Arquivo não encontrado ou FTP indisponível.')
        return redirect('arquivos')
    r = HttpResponse(dados, content_type='application/octet-stream')
    r['Content-Disposition'] = 'attachment; filename="%s"' % get_valid_filename(nome)
    return r
