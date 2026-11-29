from django.urls import path
from . import views, views_email, views_ssh, views_dns

urlpatterns = [
    path('', views.index, name='index'),
    path('api/metricas/', views.api_metricas, name='api_metricas'),
    path('api/servicos/', views.api_servicos, name='api_servicos'),
    path('api/http/', views.api_http, name='api_http'),
    path('arquivos/', views.arquivos, name='arquivos'),
    path('arquivos/enviar/', views.arquivos_upload, name='arquivos_upload'),
    path('arquivos/baixar/<str:nome>/', views.arquivos_download, name='arquivos_download'),
    path('email/', views_email.correio, name='email'),
    path('email/enviar/', views_email.email_enviar, name='email_enviar'),
    path('email/ler/<str:uid>/', views_email.email_ler, name='email_ler'),
    path('ssh/', views_ssh.ssh_view, name='ssh'),
    path('ssh/alterar/', views_ssh.ssh_alterar, name='ssh_alterar'),
    path('ssh/restaurar/', views_ssh.ssh_restaurar, name='ssh_restaurar'),
    path('logs/', views_ssh.logs, name='logs'),
    path('dns/', views_dns.dns_view, name='dns'),
    path('dns/registro/salvar/', views_dns.dns_salvar, name='dns_salvar'),
    path('dns/registro/<int:rid>/remover/', views_dns.dns_remover, name='dns_remover'),
    path('dns/versao/<int:vid>/restaurar/', views_dns.dns_restaurar, name='dns_restaurar'),
    path('api/dns/estado/', views_dns.api_dns_estado, name='api_dns_estado'),
    path('api/tarefas/<uuid:tid>/', views_dns.api_tarefa, name='api_tarefa'),
]
