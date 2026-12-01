"""Cliente do agente do laboratorio (host Windows): HTTP + HMAC-SHA256, timeout e sem segredo em log."""
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path

from django.conf import settings


class AgenteIndisponivel(Exception):
    """Sem resposta: a operacao pode ou nao ter ocorrido (exige reconciliacao)."""


class AgenteErro(Exception):
    def __init__(self, status, msg):
        super().__init__(f'{status}: {msg}')
        self.status, self.msg = status, msg


def _segredo():
    return Path(settings.LAB_AGENTE_SEGREDO_ARQ).expanduser().read_text().strip().encode()


def chamar(metodo, caminho, corpo=None, timeout=30):
    b = json.dumps(corpo).encode() if corpo is not None else b''
    t, n = str(int(time.time())), secrets.token_hex(16)
    msg = '\n'.join([metodo, caminho, t, n, hashlib.sha256(b).hexdigest()]).encode()
    assinatura = hmac.new(_segredo(), msg, hashlib.sha256).hexdigest()
    req = urllib.request.Request(settings.LAB_AGENTE_URL + caminho, data=b or None, method=metodo,
                                 headers={'X-Lab-Tempo': t, 'X-Lab-Nonce': n, 'X-Lab-Assinatura': assinatura,
                                          'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read() or b'{}')
        except ValueError:
            d = {}
        raise AgenteErro(e.code, d.get('erro', 'erro do agente'))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise AgenteIndisponivel(type(e).__name__)
