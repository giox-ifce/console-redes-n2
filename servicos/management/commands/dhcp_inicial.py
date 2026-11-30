import uuid

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from servicos import dhcp
from servicos.models import DhcpVersao

RESERVAS = [{'mac': '08:00:27:37:62:d4', 'ip': '192.168.100.20', 'hostname': 'ubuntu',
             'descricao': 'Ubuntu cliente de teste (enp0s3)'}]


class Command(BaseCommand):
    help = 'Implanta a configuracao inicial do Kea pelo mesmo fluxo do console (idempotente).'

    def handle(self, *args, **kwargs):
        if DhcpVersao.objects.filter(situacao='aplicada').exists():
            self.stdout.write('Ja existe versao aplicada; nada feito.')
            return
        usuario = User.objects.filter(is_superuser=True).order_by('id').first()
        tarefa, _ = dhcp.aplicar(usuario, RESERVAS, 'implantacao inicial', uuid.uuid4().hex)
        self.stdout.write(f'Tarefa {tarefa.id}: {tarefa.estado}\n{tarefa.resultado}')
