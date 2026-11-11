import imaplib, re, smtplib, time
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formatdate, make_msgid
from django.conf import settings

ADDR = re.compile(r'^[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+$')

def permitidas(user):
    if user.is_superuser or user.groups.filter(name='administrador').exists():
        return list(settings.MAIL_CONTAS)
    return [c for c in settings.MAIL_PERMISSOES.get(user.username, []) if c in settings.MAIL_CONTAS]

def _imap(conta):
    login, senha = settings.MAIL_CONTAS[conta]
    m = imaplib.IMAP4(settings.MAIL_HOST, 143, timeout=15)
    m.login(login, senha)
    return m

def _fechar(m):
    try: m.logout()
    except Exception: pass

def pasta_sent(m):
    typ, dados = m.list()
    for d in dados or []:
        linha = d.decode('utf-8', 'replace')
        if '\\Sent' in linha:
            return linha.rsplit(' ', 1)[-1].strip('"')
    return 'Sent'

def enviar(conta, para, assunto, corpo):
    msg = EmailMessage()
    msg['From'] = conta; msg['To'] = para; msg['Subject'] = assunto
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain=settings.MAIL_DOMAIN)
    msg.set_content(corpo)
    r = {'smtp': False, 'sent': False, 'erro_smtp': None, 'erro_sent': None}
    try:
        with smtplib.SMTP(settings.MAIL_HOST, 25, timeout=15) as s:
            s.send_message(msg)
        r['smtp'] = True
    except (smtplib.SMTPException, OSError) as e:
        r['erro_smtp'] = type(e).__name__
        return r
    try:
        m = _imap(conta)
        try:
            sent = pasta_sent(m)
            args = ('\\Seen', imaplib.Time2Internaldate(time.time()), msg.as_bytes())
            typ, _ = m.append(sent, *args)
            if typ != 'OK':
                m.create(sent)
                typ, _ = m.append(sent, *args)
            r['sent'] = (typ == 'OK')
            if not r['sent']: r['erro_sent'] = 'APPEND recusado'
        finally:
            _fechar(m)
    except (imaplib.IMAP4.error, OSError) as e:
        r['erro_sent'] = type(e).__name__
    return r

def _abrir(conta, pasta):
    m = _imap(conta)
    typ, _ = m.select(pasta_sent(m) if pasta == 'sent' else 'INBOX', readonly=True)
    if typ != 'OK':
        _fechar(m); raise imaplib.IMAP4.error('select')
    return m

def listar(conta, pasta, limite=20):
    m = _abrir(conta, pasta)
    try:
        typ, d = m.uid('search', None, 'ALL')
        out = []
        for u in d[0].split()[-limite:][::-1]:
            typ, dd = m.uid('fetch', u, '(BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])')
            h = BytesParser(policy=policy.default).parsebytes(dd[0][1], headersonly=True)
            out.append({'uid': u.decode(), 'de': str(h['From'] or ''), 'para': str(h['To'] or ''),
                        'assunto': str(h['Subject'] or '') or '(sem assunto)', 'data': str(h['Date'] or '')})
        return out
    finally:
        _fechar(m)

def ler(conta, pasta, uid):
    m = _abrir(conta, pasta)
    try:
        typ, dd = m.uid('fetch', uid, '(BODY.PEEK[])')
        msg = BytesParser(policy=policy.default).parsebytes(dd[0][1])
        corpo = msg.get_body(preferencelist=('plain',))
        return {'de': str(msg['From'] or ''), 'para': str(msg['To'] or ''),
                'assunto': str(msg['Subject'] or '') or '(sem assunto)', 'data': str(msg['Date'] or ''),
                'corpo': corpo.get_content() if corpo else '(mensagem sem texto simples)'}
    finally:
        _fechar(m)
