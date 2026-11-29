import io
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from servicos import dns, remoto
from servicos.models import AuditoriaEvento, DnsRegistro, DnsVersao, ImutavelError

NOVO = {'nome': 'intranet', 'tipo': 'A', 'valor': '192.168.100.30', 'prioridade': None, 'ttl': None}


class ValidacaoDns(TestCase):
    def test_a_valido_normalizado(self):
        r = dns.normalizar({'zona': 'direta', 'nome': 'Intranet', 'tipo': 'a', 'valor': '192.168.100.30'})
        self.assertEqual((r['nome'], r['tipo'], r['valor']), ('intranet', 'A', '192.168.100.30'))

    def test_entradas_invalidas(self):
        casos = [
            {'zona': 'direta', 'nome': '-x', 'tipo': 'A', 'valor': '192.168.100.3'},
            {'zona': 'direta', 'nome': 'x', 'tipo': 'A', 'valor': '999.1.1.1'},
            {'zona': 'direta', 'nome': 'x', 'tipo': 'A', 'valor': '8.8.8.8'},
            {'zona': 'direta', 'nome': 'x', 'tipo': 'PTR', 'valor': 'a.'},
            {'zona': 'reversa', 'nome': '300', 'tipo': 'PTR', 'valor': 'a.empresa.test.'},
            {'zona': 'direta', 'nome': '@', 'tipo': 'CNAME', 'valor': 'site'},
            {'zona': 'direta', 'nome': 't', 'tipo': 'TXT', 'valor': 'a"b'},
            {'zona': 'direta', 'nome': 'a;rm', 'tipo': 'A', 'valor': '192.168.100.3'},
            {'zona': 'x', 'nome': 'a', 'tipo': 'A', 'valor': '192.168.100.1'},
        ]
        for c in casos:
            with self.subTest(c=c), self.assertRaises(dns.ErroValidacao):
                dns.normalizar(c)

    def test_destino_relativo(self):
        r = dns.normalizar({'zona': 'direta', 'nome': 'www', 'tipo': 'CNAME', 'valor': 'site'})
        self.assertEqual(r['valor'], 'site.empresa.test.')

    def test_conflitos(self):
        with self.assertRaises(dns.ErroValidacao):
            dns.verificar([{'nome': 'www', 'tipo': 'CNAME', 'valor': 'site.empresa.test.'},
                           {'nome': 'www', 'tipo': 'A', 'valor': '192.168.100.9'}])
        a = {'nome': 'x', 'tipo': 'A', 'valor': '192.168.100.9'}
        with self.assertRaises(dns.ErroValidacao):
            dns.verificar([a, dict(a)])

    def test_gerar(self):
        t = dns.gerar('direta', [{'nome': '@', 'tipo': 'MX', 'valor': 'correio.empresa.test.', 'prioridade': 10, 'ttl': None}], 2026120101)
        self.assertIn('2026120101', t)
        self.assertIn('@ IN MX 10 correio.empresa.test.', t)


class AplicacaoDns(TestCase):
    def setUp(self):
        call_command('dns_inicial', stdout=io.StringIO())
        self.u = User.objects.create_user('adm', password='x')

    def lista(self):
        return dns._limpa(dns.registros('direta')) + [dict(NOVO)]

    @mock.patch('servicos.remoto.executar')
    def test_sucesso_e_idempotencia(self, ex):
        ex.side_effect = lambda s, a, **k: (0, f'OK serial={a[2]}\n', '')
        t, executou = dns.aplicar(self.u, 'direta', self.lista(), 'criar_registro', 'a' * 32)
        self.assertTrue(executou)
        self.assertEqual(t.estado, 'concluida')
        self.assertTrue(DnsRegistro.objects.filter(nome='intranet').exists())
        self.assertIn('intranet IN A 192.168.100.30', ex.call_args.kwargs['entrada'])
        t2, executou2 = dns.aplicar(self.u, 'direta', self.lista(), 'criar_registro', 'a' * 32)
        self.assertFalse(executou2)
        self.assertEqual(t2.pk, t.pk)
        self.assertEqual(ex.call_count, 1)

    @mock.patch('servicos.remoto.executar')
    def test_recusa_preserva_versao_valida(self, ex):
        ex.return_value = (3, 'ERRO etapa=validacao\n', '')
        t, _ = dns.aplicar(self.u, 'direta', self.lista(), 'criar_registro', 'b' * 32)
        self.assertEqual(t.estado, 'falha')
        self.assertFalse(DnsRegistro.objects.filter(nome='intranet').exists())
        self.assertEqual(DnsVersao.objects.get(tarefa=t).situacao, 'recusada')

    @mock.patch('servicos.remoto.executar')
    def test_timeout_bloqueia_e_reconcilia(self, ex):
        ex.side_effect = remoto.TimeoutRemoto()
        t, _ = dns.aplicar(self.u, 'direta', self.lista(), 'criar_registro', 'c' * 32)
        self.assertEqual(t.estado, 'desconhecido')
        ex.side_effect = remoto.ErroConexao('x')
        with self.assertRaises(dns.Ocupado):
            dns.aplicar(self.u, 'direta', self.lista(), 'criar_registro', 'd' * 32)
        v = DnsVersao.objects.get(tarefa=t)
        ex.side_effect = lambda *a, **k: (0, f'ativo=active\nserial_direta={v.serial}\nserial_reversa=1\n', '')
        dns.reconciliar()
        t.refresh_from_db()
        self.assertEqual(t.estado, 'concluida')
        self.assertTrue(DnsRegistro.objects.filter(nome='intranet').exists())


class PermissaoEAuditoria(TestCase):
    def test_leitor_nao_altera_e_tentativa_auditada(self):
        call_command('dns_inicial', stdout=io.StringIO())
        u = User.objects.create_user('leitorx', password='x')
        u.groups.add(Group.objects.get_or_create(name='leitor')[0])
        self.client.force_login(u)
        r = self.client.post(reverse('dns_salvar'), {'zona': 'direta', 'nome': 'x', 'tipo': 'A',
                                                     'valor': '192.168.100.9', 'idem': 'e' * 32})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(DnsRegistro.objects.filter(nome='x').exists())
        self.assertTrue(AuditoriaEvento.objects.filter(usuario='leitorx', resultado='negado').exists())

    def test_auditoria_imutavel(self):
        e = AuditoriaEvento.objects.create(usuario='a', perfil='leitor', recurso='r', acao='x', resultado='sucesso')
        e.acao = 'y'
        with self.assertRaises(ImutavelError):
            e.save()
        with self.assertRaises(ImutavelError):
            e.delete()
