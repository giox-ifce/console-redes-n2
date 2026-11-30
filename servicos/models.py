from django.db import models

# Create your models here.


class AlteracaoHostname(models.Model):
    usuario = models.CharField(max_length=150)
    original = models.CharField(max_length=64)
    novo = models.CharField(max_length=64)
    criado = models.DateTimeField(auto_now_add=True)
    restaurado = models.BooleanField(default=False)


# ---------------- N2: nucleo comum (tarefas e auditoria) e DNS ----------------
import uuid
from django.conf import settings as _settings


class ImutavelError(Exception):
    pass


class AuditoriaEvento(models.Model):
    """Trilha persistente. O painel nao edita nem exclui (protecao de aplicacao, nao inviolabilidade)."""
    instante = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.CharField(max_length=150, db_index=True)
    perfil = models.CharField(max_length=30)
    recurso = models.CharField(max_length=60, db_index=True)
    acao = models.CharField(max_length=60)
    resultado = models.CharField(max_length=20)  # sucesso, falha, recusado, negado, desconhecido
    correlacao = models.UUIDField(default=uuid.uuid4, db_index=True)
    detalhes = models.JSONField(default=dict, blank=True)
    origem_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-instante']

    def save(self, *args, **kwargs):
        if self.pk:
            raise ImutavelError('Evento de auditoria nao pode ser alterado.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImutavelError('Evento de auditoria nao pode ser excluido.')


class Tarefa(models.Model):
    ESTADOS = [('solicitada', 'Solicitada'), ('execucao', 'Em execução'), ('concluida', 'Concluída'),
               ('falha', 'Falha'), ('desconhecido', 'Resultado desconhecido')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chave = models.CharField(max_length=64, unique=True)  # idempotencia
    recurso = models.CharField(max_length=60, db_index=True)
    acao = models.CharField(max_length=60)
    usuario = models.ForeignKey(_settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    estado = models.CharField(max_length=20, choices=ESTADOS, default='solicitada', db_index=True)
    parametros = models.JSONField(default=dict, blank=True)
    resultado = models.TextField(blank=True)
    criada = models.DateTimeField(auto_now_add=True)
    iniciada = models.DateTimeField(null=True, blank=True)
    finalizada = models.DateTimeField(null=True, blank=True)
    duracao_ms = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['-criada']


class DnsRegistro(models.Model):
    ZONAS = [('direta', 'empresa.test'), ('reversa', '100.168.192.in-addr.arpa')]
    zona = models.CharField(max_length=10, choices=ZONAS)
    nome = models.CharField(max_length=253)
    tipo = models.CharField(max_length=6)
    valor = models.CharField(max_length=255)
    prioridade = models.PositiveIntegerField(null=True, blank=True)
    ttl = models.PositiveIntegerField(null=True, blank=True)
    protegido = models.BooleanField(default=False)

    class Meta:
        unique_together = ('zona', 'nome', 'tipo', 'valor')
        ordering = ['zona', 'nome', 'tipo']


class DnsVersao(models.Model):
    SITUACOES = [('pendente', 'Pendente'), ('aplicada', 'Aplicada'), ('recusada', 'Recusada na validação'),
                 ('falha', 'Falha (anterior mantida)'), ('desconhecida', 'Resultado desconhecido')]
    zona = models.CharField(max_length=10, choices=DnsRegistro.ZONAS)
    serial = models.BigIntegerField()
    conteudo = models.TextField()
    registros = models.JSONField(default=list)
    situacao = models.CharField(max_length=15, choices=SITUACOES, default='pendente')
    origem = models.CharField(max_length=120)
    motivo = models.CharField(max_length=300, blank=True)
    criada = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(_settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    tarefa = models.ForeignKey(Tarefa, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        ordering = ['-criada']


# ---------------- N2: DHCP (Kea) ----------------
class DhcpReserva(models.Model):
    mac = models.CharField(max_length=17, unique=True)
    ip = models.GenericIPAddressField(protocol='IPv4', unique=True)
    hostname = models.CharField(max_length=63, blank=True)
    descricao = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ['ip']


class DhcpVersao(models.Model):
    SITUACOES = [('pendente', 'Pendente'), ('aplicada', 'Aplicada'), ('recusada', 'Recusada na validação'),
                 ('falha', 'Falha (anterior mantida)'), ('desconhecida', 'Resultado desconhecido')]
    numero = models.PositiveIntegerField()
    conteudo = models.TextField()
    sha256 = models.CharField(max_length=64)
    reservas = models.JSONField(default=list)
    situacao = models.CharField(max_length=15, choices=SITUACOES, default='pendente')
    origem = models.CharField(max_length=120)
    motivo = models.CharField(max_length=500, blank=True)
    criada = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(_settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    tarefa = models.ForeignKey(Tarefa, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        ordering = ['-criada']
