import logging
import time

from django.core.management.base import BaseCommand

from servicos import lab
from servicos.models import Tarefa

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('servicos.lab')


class Command(BaseCommand):
    help = 'Executor de tarefas do laboratorio virtual (fila no banco, uma tarefa por vez, reconciliacao periodica).'

    def handle(self, *args, **kwargs):
        n = 0
        for t in Tarefa.objects.filter(recurso='lab', estado='execucao'):
            t.estado = 'desconhecido'
            t.resultado = (t.resultado + '\nExecutor reiniciado durante a execução; reconciliação necessária.').strip()[-4000:]
            t.save(update_fields=['estado', 'resultado'])
            lab.anotar(t, 'executor reiniciado durante a execução; resultado desconhecido')
            n += 1
        log.info('executor iniciado; %s tarefa(s) interrompida(s) marcada(s) para reconciliação', n)
        ultimo = 0.0
        while True:
            if time.monotonic() - ultimo > 15:
                inv = lab.reconciliar()
                log.info('reconciliação: %s', 'agente indisponível' if inv is None
                         else f'{len(inv.get("instancias", []))} VM(s) no host, órfãs={inv.get("orfas")}')
                ultimo = time.monotonic()
            try:
                trabalhou = lab.processar_uma()
            except Exception:
                log.exception('erro no executor')
                trabalhou = False
            if not trabalhou:
                time.sleep(2)
