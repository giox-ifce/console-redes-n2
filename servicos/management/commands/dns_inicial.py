from django.core.management.base import BaseCommand

from servicos import dns
from servicos.models import DnsRegistro, DnsVersao

SERIAL = 2026112901
INICIAL = {
    'direta': [('ns1', 'A', '192.168.100.10', None, True), ('site', 'A', '192.168.100.10', None, False),
               ('correio', 'A', '192.168.100.10', None, False), ('mail', 'A', '192.168.100.10', None, False),
               ('console', 'A', '192.168.100.10', None, False), ('ubuntu', 'A', '192.168.100.20', None, False),
               ('@', 'MX', 'correio.empresa.test.', 10, False)],
    'reversa': [('10', 'PTR', 'ns1.empresa.test.', None, True), ('20', 'PTR', 'ubuntu.empresa.test.', None, False)],
}


class Command(BaseCommand):
    help = 'Importa os registros das zonas instaladas manualmente e cria a versao base (idempotente).'

    def handle(self, *args, **kwargs):
        if DnsRegistro.objects.exists():
            self.stdout.write('Registros ja existem; nada feito.')
            return
        for zona, regs in INICIAL.items():
            lista = [{'nome': n, 'tipo': t, 'valor': v, 'prioridade': p, 'ttl': None, 'protegido': pr}
                     for n, t, v, p, pr in regs]
            DnsRegistro.objects.bulk_create([DnsRegistro(zona=zona, **r) for r in lista])
            DnsVersao.objects.create(zona=zona, serial=SERIAL, conteudo=dns.gerar(zona, lista, SERIAL),
                                     registros=lista, situacao='aplicada', origem='importacao inicial (Passo 10)')
        self.stdout.write(self.style.SUCCESS('Registros iniciais importados.'))
