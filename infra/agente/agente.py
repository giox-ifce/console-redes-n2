"""Agente do laboratorio virtual (host Windows) - console N2.
Aceita somente pedidos assinados (HMAC-SHA256) vindos das origens configuradas e executa
operacoes fixas do VBoxManage com argumentos separados (sem shell)."""
import ctypes, hashlib, hmac, json, logging, os, re, shutil, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PASTA = Path(__file__).resolve().parent
CONF = json.loads((PASTA / 'agente.json').read_text(encoding='utf-8-sig'))
SEGREDO = (PASTA / 'segredo.txt').read_text(encoding='utf-8-sig').strip().encode()
VBOX = CONF.get('vboxmanage', r'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe')
AMBIENTE = {k: v for k, v in os.environ.items() if k.upper() in (
    'SYSTEMROOT', 'WINDIR', 'PATH', 'PATHEXT', 'COMSPEC', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH', 'USERNAME',
    'USERDOMAIN', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP', 'PROGRAMDATA', 'PROGRAMFILES', 'VBOX_USER_HOME',
    'VBOX_INSTALL_PATH', 'VBOX_MSI_INSTALL_PATH')}
BASE, SNAP = CONF.get('base', 'BASE-LINUX-v1'), CONF.get('snapshot', 'v1')
ORIGENS = set(CONF.get('origens', ['192.168.56.10']))
ESCUTA = (CONF.get('ip', '192.168.56.1'), int(CONF.get('porta', 8765)))
PASTA_VMS = CONF.get('pasta_vms', str(Path.home() / 'VirtualBox VMs'))
PROJETO, VERSAO, JANELA = 'console-redes-n2', '1.0', 60
R_NOME = re.compile(r'^LAB-[A-Z0-9]{6,12}$')
R_OPID = re.compile(r'^[0-9a-f]{32}$')
R_MAC = re.compile(r'^[0-9A-F]{12}$')
R_HOST = re.compile(r'^lab-[a-z0-9]{4,12}$')
R_SENHA = re.compile(r'^[A-Za-z0-9]{12,32}$')
R_DONO = re.compile(r'^[A-Za-z0-9_.@+-]{1,40}$')
PERFIS = {(1, 2048), (2, 4096)}

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                    handlers=[logging.FileHandler(PASTA / 'agente.log', encoding='utf-8'), logging.StreamHandler()])
nonces, trava_nonce, trava_vbox = {}, threading.Lock(), threading.Lock()


class Erro(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status, self.msg = status, msg


def vbox(*args, timeout=60):
    try:
        r = subprocess.run([VBOX, *args], capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=timeout, env=AMBIENTE)
    except subprocess.TimeoutExpired:
        raise Erro(504, f'tempo esgotado no VBoxManage ({args[0]})')
    return r.returncode, r.stdout, r.stderr


def info(nome):
    rc, out, _ = vbox('showvminfo', nome, '--machinereadable')
    if rc:
        return None
    d = {}
    for l in out.splitlines():
        if '=' in l:
            k, v = l.split('=', 1)
            d[k.strip('"')] = v.strip('"')
    return d


def extradata(nome, chave):
    rc, out, _ = vbox('getextradata', nome, chave)
    return out.split('Value: ', 1)[1].strip() if 'Value: ' in out else None


def guestprop(nome, chave):
    rc, out, _ = vbox('guestproperty', 'get', nome, chave)
    return out.split('Value: ', 1)[1].strip() if 'Value: ' in out else None


def nomes_lab():
    rc, out, _ = vbox('list', 'vms')
    return [m.group(1) for m in re.finditer(r'^"(LAB-[A-Z0-9]{6,12})" \{', out, re.M)]


def metricas(nome):
    rc, out, _ = vbox('metrics', 'query', nome, 'CPU/Load/User,CPU/Load/Kernel,RAM/Usage/Used,Guest/RAM/Usage/Total,Guest/RAM/Usage/Free')
    d = {}
    for l in out.splitlines():
        p = l.split()
        if len(p) >= 3 and p[0] == nome:
            d[p[1]] = ' '.join(p[2:])
    return d


class FILETIME(ctypes.Structure):
    _fields_ = [('lo', ctypes.c_uint32), ('hi', ctypes.c_uint32)]


class MEMSTATUS(ctypes.Structure):
    _fields_ = [('dwLength', ctypes.c_uint32), ('dwMemoryLoad', ctypes.c_uint32), ('ullTotalPhys', ctypes.c_uint64),
                ('ullAvailPhys', ctypes.c_uint64), ('ullTotalPageFile', ctypes.c_uint64), ('ullAvailPageFile', ctypes.c_uint64),
                ('ullTotalVirtual', ctypes.c_uint64), ('ullAvailVirtual', ctypes.c_uint64), ('ullAvailExtendedVirtual', ctypes.c_uint64)]


def _tempos():
    i, k, u = FILETIME(), FILETIME(), FILETIME()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
    return [(f.hi << 32) | f.lo for f in (i, k, u)]


def host():
    a = _tempos(); time.sleep(0.5); b = _tempos()
    ocioso, total = b[0] - a[0], (b[1] - a[1]) + (b[2] - a[2])
    m = MEMSTATUS(); m.dwLength = ctypes.sizeof(MEMSTATUS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    disco = shutil.disk_usage(PASTA_VMS)
    return {'cpus_logicas': os.cpu_count(), 'cpu_uso_pct': round(100 * (1 - ocioso / total), 1) if total else None,
            'ram_total_mb': m.ullTotalPhys // 2**20, 'ram_livre_mb': m.ullAvailPhys // 2**20, 'ram_uso_pct': m.dwMemoryLoad,
            'disco_total_gb': round(disco.total / 2**30, 1), 'disco_livre_gb': round(disco.free / 2**30, 1)}


def detalhe(nome):
    i = info(nome)
    if not i:
        raise Erro(404, 'instancia inexistente')
    if extradata(nome, 'lab/projeto') != PROJETO or extradata(nome, 'lab/papel') != 'instancia':
        raise Erro(403, 'VM nao pertence ao laboratorio do projeto')
    estado = i.get('VMState')
    return {'nome': nome, 'uuid': i.get('UUID'), 'estado': estado, 'cpus': int(i.get('cpus', 0)),
            'memoria_mb': int(i.get('memory', 0)), 'mac': i.get('macaddress1'), 'dono': extradata(nome, 'lab/dono'),
            'opid': extradata(nome, 'lab/opid'), 'personalizado': guestprop(nome, '/lab/personalizado'),
            'medido': metricas(nome) if estado == 'running' else {}}


def buscar_opid(opid):
    for n in nomes_lab():
        if extradata(n, 'lab/opid') == opid:
            return n
    return None


def criar(d):
    opid, nome = str(d.get('opid', '')), str(d.get('nome', ''))
    mac, hn = str(d.get('mac', '')).upper(), str(d.get('hostname', ''))
    senha, dono = str(d.get('senha', '')), str(d.get('dono', ''))
    try:
        cpus, mem = int(d.get('cpus')), int(d.get('memoria_mb'))
    except (TypeError, ValueError):
        raise Erro(400, 'perfil invalido')
    for ok, campo in ((R_OPID.match(opid), 'opid'), (R_NOME.match(nome), 'nome'), (R_MAC.match(mac), 'mac'),
                      (R_HOST.match(hn), 'hostname'), (R_SENHA.match(senha), 'senha'), (R_DONO.match(dono), 'dono')):
        if not ok:
            raise Erro(400, f'campo invalido: {campo}')
    if str(d.get('snapshot', SNAP)) != SNAP:
        raise Erro(409, f'versao da imagem solicitada difere da publicada no agente ({SNAP})')
    if (cpus, mem) not in PERFIS:
        raise Erro(400, 'perfil de CPU/memoria nao permitido')
    if int(mac[:2], 16) & 1:
        raise Erro(400, 'MAC multicast nao permitido')
    with trava_vbox:
        existente = buscar_opid(opid)
        if existente:
            return 200, {**detalhe(existente), 'repetida': True}
        if info(nome):
            raise Erro(409, 'ja existe VM com esse nome')
        b = info(BASE)
        if not b or b.get('VMState') != 'poweroff':
            raise Erro(409, 'imagem-base ausente ou ligada')
        rc, _, err = vbox('clonevm', BASE, '--snapshot', SNAP, '--options', 'link', '--name', nome, '--register', timeout=180)
        if rc:
            raise Erro(500, 'falha ao clonar: ' + ' '.join(err.split())[:400])
        passos = [('modifyvm', nome, '--cpus', str(cpus), '--memory', str(mem), '--nic1', 'intnet', '--intnet1', 'lab',
                   '--macaddress1', mac, '--cableconnected1', 'on',
                   '--description', f'Instancia do laboratorio virtual. Dono: {dono}. Operacao: {opid}.'),
                  ('setextradata', nome, 'lab/projeto', PROJETO), ('setextradata', nome, 'lab/papel', 'instancia'),
                  ('setextradata', nome, 'lab/opid', opid), ('setextradata', nome, 'lab/dono', dono),
                  ('guestproperty', 'set', nome, '/lab/hostname', hn), ('guestproperty', 'set', nome, '/lab/senha', senha)]
        try:
            for p in passos:
                rc, _, err = vbox(*p)
                if rc:
                    raise Erro(500, f'falha em {p[0]}: ' + ' '.join(err.split())[:400])
        except Erro:
            vbox('unregistervm', nome, '--delete', timeout=120)
            logging.warning('clone parcial removido: %s', nome)
            raise
    logging.info('instancia criada %s dono=%s opid=%s cpus=%s mem=%s', nome, dono, opid, cpus, mem)
    return 201, detalhe(nome)


def iniciar(nome):
    d = detalhe(nome)
    if d['estado'] == 'running':
        return 200, d
    rc, _, err = vbox('startvm', nome, '--type', 'headless', timeout=90)
    if rc:
        raise Erro(500, 'falha ao iniciar: ' + ' '.join(err.split())[:400])
    vbox('metrics', 'setup', '--period', '5', '--samples', '1', nome)
    return 202, detalhe(nome)


def desligar(nome, corpo):
    d = detalhe(nome)
    if d['estado'] != 'running':
        return 200, d
    rc, _, err = vbox('controlvm', nome, 'poweroff' if corpo.get('forcar') else 'acpipowerbutton')
    if rc:
        raise Erro(500, 'falha ao desligar: ' + ' '.join(err.split())[:400])
    return 202, detalhe(nome)


def excluir(nome, corpo):
    d = detalhe(nome)
    if str(corpo.get('uuid', '')) != d['uuid']:
        raise Erro(409, 'UUID nao confere; exclusao recusada')
    with trava_vbox:
        if d['estado'] != 'poweroff':
            vbox('controlvm', nome, 'poweroff')
            for _ in range(20):
                if (info(nome) or {}).get('VMState') == 'poweroff':
                    break
                time.sleep(1)
        rc, _, err = vbox('unregistervm', nome, '--delete', timeout=120)
        if rc:
            raise Erro(500, 'falha ao excluir: ' + ' '.join(err.split())[:400])
    logging.info('instancia excluida %s uuid=%s', nome, d['uuid'])
    return 200, {'nome': nome, 'uuid': d['uuid'], 'excluida': True}


def inventario():
    vms = []
    for n in nomes_lab():
        try:
            vms.append(detalhe(n))
        except Erro:
            pass
    b = info(BASE) or {}
    return {'coletado_em': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'fonte': 'Windows (GetSystemTimes, GlobalMemoryStatusEx, disk_usage) + VBoxManage',
            'host': host(), 'base': {'nome': BASE, 'existe': bool(b), 'estado': b.get('VMState'),
                                     'snapshot': b.get('CurrentSnapshotName')}, 'instancias': vms}


def autenticar(metodo, caminho, corpo, h):
    t, n, a = h.get('X-Lab-Tempo', ''), h.get('X-Lab-Nonce', ''), h.get('X-Lab-Assinatura', '')
    if not (t.isdigit() and re.fullmatch(r'[0-9a-f]{32}', n) and re.fullmatch(r'[0-9a-f]{64}', a)):
        raise Erro(401, 'autenticacao ausente')
    if abs(time.time() - int(t)) > JANELA:
        raise Erro(401, 'requisicao expirada (confira os relogios)')
    msg = '\n'.join([metodo, caminho, t, n, hashlib.sha256(corpo).hexdigest()]).encode()
    if not hmac.compare_digest(hmac.new(SEGREDO, msg, hashlib.sha256).hexdigest(), a):
        raise Erro(401, 'assinatura invalida')
    with trava_nonce:
        agora = time.time()
        for k in [k for k, v in nonces.items() if agora - v > 2 * JANELA]:
            del nonces[k]
        if n in nonces:
            raise Erro(401, 'requisicao repetida')
        nonces[n] = agora


def rota(metodo, caminho, dados):
    if metodo == 'GET' and caminho == '/saude':
        return 200, {'ok': True, 'versao': VERSAO, 'vbox': vbox('--version')[1].strip()}
    if metodo == 'GET' and caminho == '/inventario':
        return 200, inventario()
    if metodo == 'POST' and caminho == '/instancias':
        return criar(dados)
    m = re.fullmatch(r'/instancias/(LAB-[A-Z0-9]{6,12})(/iniciar|/desligar)?', caminho)
    if m:
        nome, acao = m.group(1), m.group(2)
        if metodo == 'GET' and not acao:
            return 200, detalhe(nome)
        if metodo == 'POST' and acao == '/iniciar':
            return iniciar(nome)
        if metodo == 'POST' and acao == '/desligar':
            return desligar(nome, dados)
        if metodo == 'DELETE' and not acao:
            return excluir(nome, dados)
    raise Erro(404, 'rota inexistente')


class Handler(BaseHTTPRequestHandler):
    server_version = 'LabAgente/' + VERSAO

    def _tratar(self, metodo):
        t0, status, corpo = time.monotonic(), 500, {}
        try:
            if self.client_address[0] not in ORIGENS:
                raise Erro(403, 'origem nao autorizada')
            n = int(self.headers.get('Content-Length') or 0)
            if n > 8192:
                raise Erro(413, 'corpo muito grande')
            bruto = self.rfile.read(n) if n else b''
            autenticar(metodo, self.path, bruto, self.headers)
            dados = json.loads(bruto) if bruto else {}
            if not isinstance(dados, dict):
                raise Erro(400, 'JSON invalido')
            status, corpo = rota(metodo, self.path.split('?')[0], dados)
        except Erro as e:
            status, corpo = e.status, {'erro': e.msg}
        except json.JSONDecodeError:
            status, corpo = 400, {'erro': 'JSON invalido'}
        except Exception:
            logging.exception('falha interna')
            status, corpo = 500, {'erro': 'falha interna do agente'}
        b = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)
        logging.info('%s %s %s -> %s (%d ms)', self.client_address[0], metodo, self.path, status,
                     int((time.monotonic() - t0) * 1000))

    def do_GET(self):
        self._tratar('GET')

    def do_POST(self):
        self._tratar('POST')

    def do_DELETE(self):
        self._tratar('DELETE')

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    vbox('metrics', 'setup', '--period', '5', '--samples', '1')
    logging.info('agente %s escutando em %s:%s; origens=%s; base=%s/%s', VERSAO, *ESCUTA, sorted(ORIGENS), BASE, SNAP)
    ThreadingHTTPServer(ESCUTA, Handler).serve_forever()
