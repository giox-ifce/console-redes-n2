import ftplib, hashlib, io, time, urllib.request, urllib.error
from django.conf import settings

def teste_http():
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(settings.SITE_URL, timeout=5) as r:
            codigo = r.status
    except urllib.error.HTTPError as e:
        codigo = e.code
    except Exception as e:
        return {'ok': False, 'erro': type(e).__name__, 'ts': time.time()}
    return {'ok': True, 'codigo': codigo, 'ms': round((time.perf_counter() - t0) * 1000, 1),
            'ts': time.time(), 'origem': 'Debian (backend)', 'url': settings.SITE_URL}

def _ftp():
    f = ftplib.FTP(timeout=15)
    f.connect(settings.FTP_HOST, 21)
    f.login(settings.FTP_USER, settings.FTP_PASS)
    f.set_pasv(True)
    f.cwd(settings.FTP_DIR)
    return f

def _fim(f):
    try: f.quit()
    except Exception: pass

def ftp_lista():
    f = _ftp()
    try:
        f.voidcmd('TYPE I')
        out = []
        for nome in sorted(f.nlst()):
            try: tam = f.size(nome)
            except ftplib.error_perm: tam = None
            out.append({'nome': nome, 'tam': tam})
        return out
    finally:
        _fim(f)

def ftp_enviar(nome, fileobj):
    f = _ftp()
    try:
        f.storbinary('STOR ' + nome, fileobj)
    finally:
        _fim(f)

def ftp_baixar(nome):
    f = _ftp()
    try:
        if nome not in f.nlst():
            raise FileNotFoundError(nome)
        buf = io.BytesIO()
        f.retrbinary('RETR ' + nome, buf.write)
        return buf.getvalue()
    finally:
        _fim(f)

def http_baixar(nome):
    try:
        with urllib.request.urlopen(settings.SITE_URL + 'arquivos/' + nome, timeout=10) as r:
            return r.read()
    except Exception:
        return None

def sha(b):
    return hashlib.sha256(b).hexdigest() if b is not None else None
