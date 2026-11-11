from django.urls import path
from . import views, views_email, views_ssh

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
]
