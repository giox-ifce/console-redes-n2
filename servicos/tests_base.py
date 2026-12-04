from unittest import mock

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from servicos import base
from servicos.models import ConfigVersao, Servidor


def falso(args, timeout=30):
    if args[0] == 'acao':
        return ('ssh', 0, 'ativo=' + ('inactive' if args[2] == 'stop' else 'active') + '\nsaude=ok\n', '')
    if args[0] == 'cfg-ler':
        return ('ssh', 0, 'valor=6\n', '')
    if args[0] == 'cfg-aplicar':
        return ('local', 0, f'OK valor={args[2]}\n', '')
    return ('ssh', 0, '', '')


class BaseTestes(TestCase):
    def setUp(self):
        g = lambda n: Group.objects.get_or_create(name=n)[0]
        self.adm = User.objects.create_user('admb', password='x'); self.adm.groups.add(g('administrador'))
        self.op = User.objects.create_user('opb1', password='x'); self.op.groups.add(g('operador'))
        Servidor.objects.create(nome='nobo', endereco='192.168.100.10').operadores.add(self.op)
        self.le = User.objects.create_user('leb1', password='x'); self.le.groups.add(g('leitor'))

    @mock.patch('servicos.base.executar', side_effect=falso)
    def test_ciclo_de_vida_verificado(self, _):
        t, nova = base.acao(self.op, 'vsftpd', 'restart', 'a' * 32)
        self.assertEqual((t.estado, nova), ('concluida', True))
        t2, nova2 = base.acao(self.op, 'vsftpd', 'restart', 'a' * 32)
        self.assertFalse(nova2)
        with self.assertRaises(base.ErroValidacao):
            base.acao(self.op, 'apache2', 'stop', 'b' * 32)

    @mock.patch('servicos.remoto.executar', return_value=(0, 'ativo=active\n', ''))
    @mock.patch('servicos.base.executar', side_effect=falso)
    def test_configuracao_validada_e_versionada(self, *_):
        with self.assertRaises(base.ErroValidacao):
            base.config_aplicar(self.adm, 'ssh_max_auth_tries', '99')
        v = base.config_aplicar(self.adm, 'ssh_max_auth_tries', '4')
        self.assertEqual((v.situacao, v.anterior, v.valor), ('aplicada', 6, 4))
        self.assertIn('nova conexão SSH confirmada', v.motivo)

    def test_permissoes(self):
        self.client.force_login(self.op)
        self.assertEqual(self.client.post(reverse('base_config'), {'parametro': 'ssh_max_auth_tries', 'valor': '4'}).status_code, 403)
        self.client.force_login(self.le)
        self.assertEqual(self.client.post(reverse('base_acao'), {'unidade': 'vsftpd', 'op': 'stop', 'idem': 'c' * 32}).status_code, 403)
        self.assertFalse(ConfigVersao.objects.exists())
