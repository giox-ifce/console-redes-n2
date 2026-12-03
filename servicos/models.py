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


# ---------------- N2: laboratorio virtual ----------------
class CapacidadeLab(models.Model):
    """Linha unica usada como trava de escrita na admissao (serializa reservas concorrentes)."""
    versao = models.PositiveIntegerField(default=0)


class ImagemBase(models.Model):
    nome = models.CharField(max_length=40)
    versao = models.CharField(max_length=20)
    snapshot = models.CharField(max_length=40)
    sha256 = models.CharField(max_length=64)
    sistema = models.CharField(max_length=120)
    descricao = models.CharField(max_length=300, blank=True)
    publicada_em = models.DateField()
    ativa = models.BooleanField(default=True)

    class Meta:
        unique_together = ('nome', 'versao')

    def __str__(self):
        return f'{self.nome} ({self.versao})'


class PerfilVM(models.Model):
    nome = models.CharField(max_length=30, unique=True)
    cpus = models.PositiveSmallIntegerField()
    memoria_mb = models.PositiveIntegerField()
    descricao = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ['cpus']

    def __str__(self):
        return f'{self.nome} ({self.cpus} vCPU / {self.memoria_mb // 1024} GiB)'


class InstanciaVM(models.Model):
    ESTADOS = [('solicitada', 'Solicitada'), ('criando', 'Em criação'), ('iniciando', 'Iniciando'),
               ('disponivel', 'Disponível'), ('desligada', 'Desligada'), ('falha', 'Falha'),
               ('excluindo', 'Em exclusão'), ('excluida', 'Excluída')]
    opid = models.CharField(max_length=32, unique=True)
    nome = models.CharField(max_length=20, unique=True)
    hostname = models.CharField(max_length=20)
    dono = models.ForeignKey(_settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    perfil = models.ForeignKey(PerfilVM, on_delete=models.PROTECT)
    imagem = models.ForeignKey(ImagemBase, on_delete=models.PROTECT)
    mac = models.CharField(max_length=12, unique=True)
    ip = models.GenericIPAddressField(protocol='IPv4', null=True, blank=True)
    uuid_vbox = models.CharField(max_length=36, blank=True)
    senha_cifrada = models.TextField(blank=True)
    estado = models.CharField(max_length=12, choices=ESTADOS, default='solicitada', db_index=True)
    reserva_ativa = models.BooleanField(default=True)
    pronta_em_s = models.PositiveIntegerField(null=True, blank=True)
    erro = models.CharField(max_length=300, blank=True)
    criada = models.DateTimeField(auto_now_add=True)
    atualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-criada']

    def mac_formatado(self):
        return ':'.join(self.mac[i:i + 2] for i in range(0, 12, 2)).lower()


class EventoInstancia(models.Model):
    instancia = models.ForeignKey(InstanciaVM, on_delete=models.CASCADE, related_name='eventos')
    de = models.CharField(max_length=12, blank=True)
    para = models.CharField(max_length=12)
    detalhe = models.CharField(max_length=300, blank=True)
    instante = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['instante']


# ---------------- N2: VPN entre redes (WireGuard) ----------------
class VpnPar(models.Model):
    nome = models.CharField(max_length=31, unique=True)
    chave_publica = models.CharField(max_length=44, unique=True)
    ip_tunel = models.GenericIPAddressField(protocol='IPv4', unique=True)
    redes = models.CharField(max_length=200, blank=True)
    keepalive = models.PositiveSmallIntegerField(default=25)
    chave_privada_cifrada = models.TextField(blank=True)   # so ate o download unico
    baixado_em = models.DateTimeField(null=True, blank=True)
    ativo = models.BooleanField(default=False)
    criado_por = models.ForeignKey(_settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    criado = models.DateTimeField(auto_now_add=True)
    revogado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['ip_tunel']


class VpnVersao(models.Model):
    SITUACOES = [('pendente', 'Pendente'), ('aplicada', 'Aplicada'), ('recusada', 'Recusada na validação'),
                 ('falha', 'Falha (anterior mantida)'), ('desconhecida', 'Resultado desconhecido')]
    numero = models.PositiveIntegerField()
    conteudo = models.TextField()
    sha256 = models.CharField(max_length=64)
    pares = models.JSONField(default=list)
    situacao = models.CharField(max_length=15, choices=SITUACOES, default='pendente')
    origem = models.CharField(max_length=120)
    motivo = models.CharField(max_length=500, blank=True)
    criada = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(_settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    tarefa = models.ForeignKey(Tarefa, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        ordering = ['-criada']


# ---------------- N2: VPN entre redes (WireGuard) ----------------
class VpnPar(models.Model):
    nome = models.CharField(max_length=31, unique=True)
    chave_publica = models.CharField(max_length=44, unique=True)
    ip_tunel = models.GenericIPAddressField(protocol='IPv4', unique=True)
    redes = models.CharField(max_length=200, blank=True)
    keepalive = models.PositiveSmallIntegerField(default=25)
    chave_privada_cifrada = models.TextField(blank=True)   # so ate o download unico
    baixado_em = models.DateTimeField(null=True, blank=True)
    ativo = models.BooleanField(default=False)
    criado_por = models.ForeignKey(_settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    criado = models.DateTimeField(auto_now_add=True)
    revogado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['ip_tunel']


class VpnVersao(models.Model):
    SITUACOES = [('pendente', 'Pendente'), ('aplicada', 'Aplicada'), ('recusada', 'Recusada na validação'),
                 ('falha', 'Falha (anterior mantida)'), ('desconhecida', 'Resultado desconhecido')]
    numero = models.PositiveIntegerField()
    conteudo = models.TextField()
    sha256 = models.CharField(max_length=64)
    pares = models.JSONField(default=list)
    situacao = models.CharField(max_length=15, choices=SITUACOES, default='pendente')
    origem = models.CharField(max_length=120)
    motivo = models.CharField(max_length=500, blank=True)
    criada = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(_settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    tarefa = models.ForeignKey(Tarefa, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        ordering = ['-criada']
