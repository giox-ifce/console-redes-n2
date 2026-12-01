import datetime

from django.core.management.base import BaseCommand

from servicos.models import ImagemBase, PerfilVM


class Command(BaseCommand):
    help = 'Publica a imagem-base e os perfis do laboratorio (idempotente).'

    def handle(self, *args, **kwargs):
        ImagemBase.objects.update_or_create(nome='BASE-LINUX-v1', versao='v1', defaults={
            'snapshot': 'v1', 'sha256': '5a274caaefae1397566b9e4b1dd7d953dc016a8783b0f4d8737d0e0ba7ab2e93',
            'sistema': 'Debian 13.6 + Xfce + xrdp + VirtualBox Guest Additions 7.2.16',
            'descricao': 'Desktop Linux padronizado; personalização na 1ª inicialização (hostname, machine-id, chaves SSH, senha).',
            'publicada_em': datetime.date(2026, 12, 1)})
        PerfilVM.objects.update_or_create(nome='leve', defaults={'cpus': 1, 'memoria_mb': 2048, 'descricao': 'Uso geral: navegador e editor'})
        PerfilVM.objects.update_or_create(nome='padrao', defaults={'cpus': 2, 'memoria_mb': 4096, 'descricao': 'Programação e compilação'})
        self.stdout.write(self.style.SUCCESS('Catálogo publicado: 1 imagem, 2 perfis.'))
