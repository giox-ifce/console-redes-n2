import time

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase
from django.urls import reverse

from servicos.models import AuditoriaEvento, Servidor

SENHA = 'Teste@Seg2026x'


class Seguranca(TestCase):
    def setUp(self):
        srv = Servidor.objects.create(nome='nobo', endereco='192.168.100.10')
        g = lambda n: Group.objects.get_or_create(name=n)[0]
        for nome, perfil in (('adm1', 'administrador'), ('op1x', 'operador'), ('op2x', 'operador'), ('le1x', 'leitor')):
            User.objects.create_user(nome, password=SENHA).groups.add(g(perfil))
        srv.operadores.add(User.objects.get(username='op1x'))

    def entrar(self, u, senha=SENHA):
        return self.client.post(reverse('login'), {'username': u, 'password': senha})

    def sair(self):
        self.client.post(reverse('logout'))

    def test_limite_de_tentativas(self):
        for _ in range(5):
            self.entrar('op1x', 'errada')
        r = self.entrar('op1x')
        self.assertEqual(r.status_code, 429)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertTrue(AuditoriaEvento.objects.filter(acao='login', resultado='recusado').exists())
        self.assertFalse(any('errada' in str(e.detalhes) for e in AuditoriaEvento.objects.all()))

    def test_sessao_expira_sem_executar_acao(self):
        self.entrar('op1x')
        s = self.client.session
        s['ultimo'] = int(time.time()) - 3600
        s.save()
        r = self.client.post(reverse('dns_salvar'), {'zona': 'direta'})
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse('login'), r['Location'])
        self.assertTrue(AuditoriaEvento.objects.filter(acao='expirada').exists())
        self.assertFalse(AuditoriaEvento.objects.filter(recurso='dns', acao='criar_registro').exists())

    def test_escopo_do_operador(self):
        self.entrar('op2x')
        self.assertEqual(self.client.post(reverse('dns_salvar'), {'zona': 'direta'}).status_code, 403)
        self.assertTrue(any('escopo' in str(e.detalhes) for e in AuditoriaEvento.objects.filter(usuario='op2x', resultado='negado')))
        self.sair()
        self.entrar('op1x')
        self.assertEqual(self.client.post(reverse('dns_salvar'), {'zona': 'direta'}).status_code, 302)

    def test_matriz_auditoria_usuarios_e_configuracao(self):
        self.entrar('le1x')
        self.assertEqual(self.client.get(reverse('auditoria')).status_code, 403)
        self.sair()
        self.entrar('op1x')
        r = self.client.get(reverse('auditoria'))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(all(e.usuario == 'op1x' for e in r.context['pagina']))
        self.assertEqual(self.client.get(reverse('usuarios')).status_code, 403)
        self.assertEqual(self.client.post(reverse('ssh_alterar'), {}).status_code, 403)
        self.sair()
        self.entrar('adm1')
        self.client.post(reverse('usuarios'), {'acao': 'criar', 'username': 'novo1', 'senha': '123', 'perfil': 'leitor'})
        self.assertFalse(User.objects.filter(username='novo1').exists())
        self.client.post(reverse('usuarios'), {'acao': 'criar', 'username': 'novo1', 'senha': 'Forte#Senha2026', 'perfil': 'operador', 'servidores': ['nobo']})
        self.assertTrue(User.objects.get(username='novo1').servidores.filter(nome='nobo').exists())

    def test_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(User.objects.get(username='op1x'))
        self.assertEqual(c.post(reverse('dns_salvar'), {'zona': 'direta'}).status_code, 403)
