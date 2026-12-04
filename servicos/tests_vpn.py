import base64
import io
import tempfile
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet
from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.urls import reverse

from servicos import lab, vpn
from servicos.models import AuditoriaEvento, VpnPar, VpnVersao

CHAVE = Path(tempfile.gettempdir()) / 'vpn_chave_teste'
CHAVE.write_bytes(Fernet.generate_key())
SERVIDOR = base64.b64encode(b'S' * 32).decode()


def remoto_falso(rc_aplicar=0):
    def executar(script, args, entrada=None, timeout=30):
        if args[0] == 'aplicar':
            return (0, f'OK sha256={args[1]}\n', '') if rc_aplicar == 0 else (rc_aplicar, 'ERRO etapa=politica\n', '')
        if args[0] == 'estado':
            return 0, f'ativo=active\npolitica=ativa\nchave_publica={SERVIDOR}\nporta=51820\nsha256=x\n', ''
        return 0, '', ''
    return executar


@override_settings(LAB_CHAVE_ARQ=str(CHAVE))
class VpnTestes(TestCase):
    def setUp(self):
        self.op = User.objects.create_user('opv', password='x')
        self.op.groups.add(Group.objects.get_or_create(name='operador')[0])
        from servicos.models import Servidor
        Servidor.objects.create(nome='nobo', endereco='192.168.100.10').operadores.add(self.op)

    def test_chaves_wireguard(self):
        priv, pub = vpn.gerar_chaves()
        self.assertEqual((len(priv), len(pub)), (44, 44))
        self.assertTrue(pub.endswith('='))

    def test_validacao(self):
        for d in ({'nome': 'A b'}, {'nome': 'filial', 'redes': '192.168.100.0/24'}, {'nome': 'filial', 'redes': '172.16.10.0/24'},
                  {'nome': 'filial', 'redes': '10.10.10.0/25'}, {'nome': 'filial', 'redes': '8.8.8.0/24'},
                  {'nome': 'filial', 'redes': '192.168.200.1/24'}):
            with self.subTest(d=d), self.assertRaises(vpn.ErroValidacao):
                vpn.normalizar(d)
        self.assertEqual(vpn.normalizar({'nome': 'Filial', 'redes': '192.168.200.0/24'}), ('filial', '192.168.200.0/24'))

    def test_bloco(self):
        b = vpn.gerar_bloco([{'nome': 'filial', 'chave_publica': SERVIDOR, 'ip_tunel': '10.10.10.2', 'redes': '192.168.200.0/24', 'keepalive': 25}])
        self.assertIn('AllowedIPs = 10.10.10.2/32, 192.168.200.0/24', b)
        self.assertEqual(vpn.gerar_bloco([]), '')

    def test_criar_baixar_uma_vez_e_revogar(self):
        self.client.force_login(self.op)
        with mock.patch('servicos.remoto.executar', side_effect=remoto_falso()):
            self.client.post(reverse('vpn_criar'), {'nome': 'filial', 'redes': '192.168.200.0/24', 'idem': 'a' * 32})
            par = VpnPar.objects.get(nome='filial')
            self.assertTrue(par.ativo)
            self.assertEqual(par.ip_tunel, '10.10.10.2')
            privada = lab.decifrar(par.chave_privada_cifrada)
            self.assertNotIn(privada, par.chave_privada_cifrada)
            r1 = self.client.get(reverse('vpn_baixar', args=[par.id]))
            self.assertEqual(r1.status_code, 200)
            self.assertIn(f'PrivateKey = {privada}', r1.content.decode())
            self.assertIn('AllowedIPs = 10.10.10.0/24, 172.16.10.0/24', r1.content.decode())
            r2 = self.client.get(reverse('vpn_baixar', args=[par.id]))
            self.assertEqual(r2.status_code, 302)
            par.refresh_from_db()
            self.assertEqual(par.chave_privada_cifrada, '')
            self.client.post(reverse('vpn_revogar', args=[par.id]), {'idem': 'b' * 32})
            par.refresh_from_db()
            self.assertFalse(par.ativo)
        self.assertFalse(AuditoriaEvento.objects.filter(detalhes__icontains=privada).exists())

    def test_recusa_nao_cria_par(self):
        self.client.force_login(self.op)
        with mock.patch('servicos.remoto.executar', side_effect=remoto_falso(rc_aplicar=3)):
            self.client.post(reverse('vpn_criar'), {'nome': 'filial', 'idem': 'c' * 32})
        self.assertFalse(VpnPar.objects.exists())
        self.assertEqual(VpnVersao.objects.get().situacao, 'recusada')

    def test_leitor_e_outro_usuario_negados(self):
        leitor = User.objects.create_user('lv', password='x')
        leitor.groups.add(Group.objects.get_or_create(name='leitor')[0])
        self.client.force_login(leitor)
        self.assertEqual(self.client.post(reverse('vpn_criar'), {'nome': 'x1', 'idem': 'd' * 32}).status_code, 403)
        par = VpnPar.objects.create(nome='p1', chave_publica=SERVIDOR, ip_tunel='10.10.10.9', ativo=True,
                                    chave_privada_cifrada='x', criado_por=self.op)
        outro = User.objects.create_user('op2', password='x')
        outro.groups.add(Group.objects.get(name='operador'))
        self.client.force_login(outro)
        self.assertEqual(self.client.get(reverse('vpn_baixar', args=[par.id])).status_code, 403)
