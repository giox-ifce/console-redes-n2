import io
import tempfile
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from servicos import lab
from servicos.models import AuditoriaEvento, ImagemBase, InstanciaVM, PerfilVM, Tarefa

CHAVE = Path(tempfile.gettempdir()) / 'lab_chave_teste'
CHAVE.write_bytes(Fernet.generate_key())


@override_settings(LAB_CHAVE_ARQ=str(CHAVE), LAB_LIMITE_CPUS=4, LAB_LIMITE_MEMORIA_MB=6144, LAB_COTA_POR_USUARIO=1)
class LabTestes(TestCase):
    def setUp(self):
        call_command('lab_catalogo', stdout=io.StringIO())
        self.img = ImagemBase.objects.get(ativa=True)
        self.leve, self.padrao = PerfilVM.objects.get(nome='leve'), PerfilVM.objects.get(nome='padrao')
        g = Group.objects.get_or_create(name='operador')[0]
        self.a = User.objects.create_user('opa', password='x')
        self.b = User.objects.create_user('opb', password='x')
        self.a.groups.add(g)
        self.b.groups.add(g)

    def agente_falso(self, chamadas):
        estado = {}

        def chamar(metodo, caminho, corpo=None, timeout=30):
            chamadas.append((metodo, caminho))
            if metodo == 'POST' and caminho == '/instancias':
                estado['opid'] = corpo['opid']
                return 201, {'uuid': 'uuid-teste', 'estado': 'poweroff'}
            if metodo == 'GET' and caminho == '/inventario':
                return 200, {'instancias': [], 'host': {}}
            if metodo == 'GET':
                return 200, {'estado': 'poweroff', 'uuid': 'uuid-teste', 'opid': estado.get('opid')}
            return 200, {}
        return chamar

    def test_cota_por_usuario(self):
        lab.solicitar(self.a, self.leve, self.img, 'a' * 32)
        with self.assertRaises(lab.Recusado):
            lab.solicitar(self.a, self.leve, self.img, 'b' * 32)

    def test_capacidade_nao_excede(self):
        lab.solicitar(self.a, self.padrao, self.img, 'a' * 32)
        with self.assertRaises(lab.Recusado):
            lab.solicitar(self.b, self.padrao, self.img, 'b' * 32)
        self.assertEqual(InstanciaVM.objects.count(), 1)

    def test_repeticao_nao_duplica(self):
        t1, n1 = lab.solicitar(self.a, self.leve, self.img, 'c' * 32)
        t2, n2 = lab.solicitar(self.a, self.leve, self.img, 'c' * 32)
        self.assertTrue(n1)
        self.assertFalse(n2)
        self.assertEqual(t1.pk, t2.pk)
        self.assertEqual(InstanciaVM.objects.count(), 1)

    @mock.patch('servicos.lab.time.sleep')
    @mock.patch('servicos.lab.rdp_responde', return_value=True)
    @mock.patch('servicos.lab.endereco_por_mac', return_value='192.168.100.101')
    def test_criacao_ate_disponivel(self, *_):
        ch = []
        with mock.patch('servicos.agente.chamar', side_effect=self.agente_falso(ch)):
            t, _ = lab.solicitar(self.a, self.leve, self.img, 'd' * 32)
            lab.processar_uma()
        inst = InstanciaVM.objects.get()
        t.refresh_from_db()
        self.assertEqual((inst.estado, inst.ip, t.estado), ('disponivel', '192.168.100.101', 'concluida'))
        self.assertEqual(list(inst.eventos.values_list('para', flat=True)), ['solicitada', 'criando', 'iniciando', 'disponivel'])
        self.assertIn(('POST', '/instancias'), ch)

    @mock.patch('servicos.lab.PRONTIDAO_S', 0)
    @mock.patch('servicos.lab.endereco_por_mac', return_value=None)
    def test_falha_remove_clone_e_libera_reserva(self, *_):
        ch = []
        with mock.patch('servicos.agente.chamar', side_effect=self.agente_falso(ch)):
            t, _ = lab.solicitar(self.a, self.padrao, self.img, 'e' * 32)
            lab.processar_uma()
        inst = InstanciaVM.objects.get()
        t.refresh_from_db()
        self.assertEqual((inst.estado, inst.reserva_ativa, t.estado), ('falha', False, 'falha'))
        self.assertIn(('DELETE', f'/instancias/{inst.nome}'), ch)
        self.assertEqual(lab.capacidade()['cpus_reservadas'], 0)

    def test_outro_usuario_negado(self):
        lab.solicitar(self.a, self.leve, self.img, 'f' * 32)
        inst = InstanciaVM.objects.get()
        lab.mudar(inst, 'disponivel')
        self.client.force_login(self.b)
        r1 = self.client.post(reverse('lab_operar', args=[inst.id, 'desligar']), {'idem': '1' * 32})
        r2 = self.client.get(reverse('lab_acesso', args=[inst.id]))
        self.assertEqual((r1.status_code, r2.status_code), (403, 403))
        self.assertEqual(AuditoriaEvento.objects.filter(usuario='opb', resultado='negado').count(), 2)

    def test_leitor_nao_solicita(self):
        u = User.objects.create_user('leit', password='x')
        u.groups.add(Group.objects.get_or_create(name='leitor')[0])
        self.client.force_login(u)
        r = self.client.post(reverse('lab_solicitar'), {'idem': '2' * 32, 'perfil': self.leve.id, 'imagem': self.img.id})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(InstanciaVM.objects.exists())

    def test_reconciliacao_retoma_tarefa(self):
        t, _ = lab.solicitar(self.a, self.leve, self.img, '3' * 32)
        Tarefa.objects.filter(pk=t.pk).update(estado='desconhecido')
        with mock.patch('servicos.agente.chamar', return_value=(200, {'instancias': [], 'host': {}})):
            lab.reconciliar()
        t.refresh_from_db()
        self.assertEqual(t.estado, 'solicitada')
