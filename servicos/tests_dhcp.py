import json
import time
from unittest import mock

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from servicos import dhcp, remoto
from servicos.models import AuditoriaEvento, DhcpReserva, DhcpVersao

UBU = {'mac': '08-00-27-37-62-D4', 'ip': '192.168.100.20', 'hostname': 'ubuntu'}


class ValidacaoDhcp(TestCase):
    def test_normaliza(self):
        r = dhcp.normalizar(UBU)
        self.assertEqual((r['mac'], r['ip']), ('08:00:27:37:62:d4', '192.168.100.20'))

    def test_invalidas(self):
        casos = [{'mac': 'xx', 'ip': '192.168.100.20'}, {'mac': '01:00:5e:00:00:01', 'ip': '192.168.100.20'},
                 {'mac': '08:00:27:00:00:01', 'ip': '10.0.2.20'}, {'mac': '08:00:27:00:00:01', 'ip': '192.168.100.10'},
                 {'mac': '08:00:27:00:00:01', 'ip': '192.168.100.120'}, {'mac': '08:00:27:00:00:01', 'ip': '192.168.100.255'},
                 {'mac': '08:00:27:00:00:01', 'ip': '192.168.100.30', 'hostname': 'a b'}]
        for c in casos:
            with self.subTest(c=c), self.assertRaises(dhcp.ErroValidacao):
                dhcp.normalizar(c)

    def test_duplicidade(self):
        a = dhcp.normalizar(UBU)
        b = dhcp.normalizar({'mac': '08:00:27:00:00:02', 'ip': '192.168.100.20'})
        with self.assertRaises(dhcp.ErroValidacao):
            dhcp.verificar([a, b])

    def test_configuracao_segura(self):
        c = json.loads(dhcp.gerar([dhcp.normalizar(UBU)]))['Dhcp4']
        self.assertEqual(c['interfaces-config']['interfaces'], ['enp0s8'])
        nomes = [o['name'] for o in c['subnet4'][0]['option-data']]
        self.assertIn('domain-name-servers', nomes)
        self.assertNotIn('routers', nomes)
        self.assertEqual(c['subnet4'][0]['reservations'][0]['ip-address'], '192.168.100.20')

    def test_concessoes_e_conflito(self):
        agora = time.time()
        csv = ('address,hwaddr,client_id,valid_lifetime,expire,subnet_id,fqdn_fwd,fqdn_rev,hostname,state,user_context,pool_id\n'
               f'192.168.100.20,08:00:27:37:62:d4,,3600,{int(agora) + 3000},1,0,0,servidor-teste,0,,0\n'
               f'192.168.100.101,08:00:27:aa:bb:cc,,3600,{int(agora) - 10},1,0,0,velho,0,,0\n')
        lista = dhcp.interpretar_concessoes(csv, {'08:00:27:37:62:d4': '192.168.100.20'}, agora)
        self.assertEqual([c['situacao'] for c in lista], ['ativa', 'expirada'])
        self.assertTrue(lista[0]['reservada'])
        self.assertIsNotNone(dhcp.conflito_concessao({'ip': '192.168.100.20', 'mac': '08:00:27:00:00:09'}, lista))
        self.assertIsNone(dhcp.conflito_concessao({'ip': '192.168.100.20', 'mac': '08:00:27:37:62:d4'}, lista))


class AplicacaoDhcp(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('adm', password='x')

    @mock.patch('servicos.remoto.executar')
    def test_sucesso_idempotencia_e_recusa(self, ex):
        ex.side_effect = lambda s, a, **k: (0, f'OK sha256={a[1]}\n', '')
        t, executou = dhcp.aplicar(self.u, [dhcp.normalizar(UBU)], 'criar_reserva', 'a' * 32)
        self.assertEqual(t.estado, 'concluida')
        self.assertTrue(DhcpReserva.objects.filter(ip='192.168.100.20').exists())
        _, executou2 = dhcp.aplicar(self.u, [dhcp.normalizar(UBU)], 'criar_reserva', 'a' * 32)
        self.assertFalse(executou2)
        ex.side_effect = None
        ex.return_value = (3, 'ERRO etapa=validacao\n', '')
        outra = dhcp.normalizar({'mac': '08:00:27:00:00:03', 'ip': '192.168.100.30'})
        t2, _ = dhcp.aplicar(self.u, [dhcp.normalizar(UBU), outra], 'criar_reserva', 'b' * 32)
        self.assertEqual(t2.estado, 'falha')
        self.assertFalse(DhcpReserva.objects.filter(ip='192.168.100.30').exists())
        self.assertEqual(DhcpVersao.objects.get(tarefa=t2).situacao, 'recusada')

    def test_leitor_negado(self):
        u = User.objects.create_user('leitord', password='x')
        u.groups.add(Group.objects.get_or_create(name='leitor')[0])
        self.client.force_login(u)
        r = self.client.post(reverse('dhcp_salvar'), {'mac': '08:00:27:00:00:05', 'ip': '192.168.100.31', 'idem': 'c' * 32})
        self.assertEqual(r.status_code, 403)
        self.assertTrue(AuditoriaEvento.objects.filter(usuario='leitord', resultado='negado').exists())
