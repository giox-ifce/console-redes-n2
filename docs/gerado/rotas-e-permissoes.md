# Rotas e permissões (gerado do código)

Gerado por `docs/ferramentas/gerar_docs.py`. Não editar à mão.

| Caminho | Nome | View | Método | Perfis exigidos | Escopo de servidor |
|---|---|---|---|---|---|
| `/admin/login/` | login | `django.contrib.admin.sites.login` | GET | público (formulário de login) | — |
| `/accounts/login/` | login | `django.contrib.auth.views.dispatch` | GET | público (formulário de login) | — |
| `/accounts/login/` | login | `django.contrib.auth.views.dispatch` | GET | público (formulário de login) | — |
| `/` | index | `servicos.views.index` | GET | LEITURA = leitor, operador, administrador | — |
| `/api/metricas/` | api_metricas | `servicos.views.api_metricas` | GET | LEITURA = leitor, operador, administrador | — |
| `/api/servicos/` | api_servicos | `servicos.views.api_servicos` | GET | LEITURA = leitor, operador, administrador | — |
| `/api/http/` | api_http | `servicos.views.api_http` | GET | LEITURA = leitor, operador, administrador | — |
| `/arquivos/` | arquivos | `servicos.views.arquivos` | GET | LEITURA = leitor, operador, administrador | — |
| `/arquivos/enviar/` | arquivos_upload | `servicos.views.arquivos_upload` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/arquivos/baixar/<str:nome>/` | arquivos_download | `servicos.views.arquivos_download` | GET | LEITURA = leitor, operador, administrador | — |
| `/email/` | email | `servicos.views_email.correio` | GET | LEITURA = leitor, operador, administrador | — |
| `/email/enviar/` | email_enviar | `servicos.views_email.email_enviar` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/email/ler/<str:uid>/` | email_ler | `servicos.views_email.email_ler` | GET | LEITURA = leitor, operador, administrador | — |
| `/ssh/` | ssh | `servicos.views_ssh.ssh_view` | GET | LEITURA = leitor, operador, administrador | — |
| `/ssh/alterar/` | ssh_alterar | `servicos.views_ssh.ssh_alterar` | POST | ADMIN = administrador | — (administrador: todos) |
| `/ssh/restaurar/` | ssh_restaurar | `servicos.views_ssh.ssh_restaurar` | POST | ADMIN = administrador | — (administrador: todos) |
| `/logs/` | logs | `servicos.views_ssh.logs` | GET | LEITURA = leitor, operador, administrador | — |
| `/dns/` | dns | `servicos.views_dns.dns_view` | GET | LEITURA = leitor, operador, administrador | — |
| `/dns/registro/salvar/` | dns_salvar | `servicos.views_dns.dns_salvar` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/dns/registro/<int:rid>/remover/` | dns_remover | `servicos.views_dns.dns_remover` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/dns/versao/<int:vid>/restaurar/` | dns_restaurar | `servicos.views_dns.dns_restaurar` | POST | ADMIN = administrador | — (administrador: todos) |
| `/api/dns/estado/` | api_dns_estado | `servicos.views_dns.api_dns_estado` | GET | LEITURA = leitor, operador, administrador | — |
| `/api/tarefas/<uuid:tid>/` | api_tarefa | `servicos.views_dns.api_tarefa` | GET | LEITURA = leitor, operador, administrador | — |
| `/dhcp/` | dhcp | `servicos.views_dhcp.dhcp_view` | GET | LEITURA = leitor, operador, administrador | — |
| `/dhcp/reserva/salvar/` | dhcp_salvar | `servicos.views_dhcp.dhcp_salvar` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/dhcp/reserva/<int:rid>/remover/` | dhcp_remover | `servicos.views_dhcp.dhcp_remover` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/dhcp/versao/<int:vid>/restaurar/` | dhcp_restaurar | `servicos.views_dhcp.dhcp_restaurar` | POST | ADMIN = administrador | — (administrador: todos) |
| `/api/dhcp/estado/` | api_dhcp_estado | `servicos.views_dhcp.api_dhcp_estado` | GET | LEITURA = leitor, operador, administrador | — |
| `/lab/` | lab | `servicos.views_lab.lab_view` | GET | LEITURA = leitor, operador, administrador | — |
| `/lab/solicitar/` | lab_solicitar | `servicos.views_lab.lab_solicitar` | POST | ESCRITA = operador, administrador | host |
| `/lab/<int:iid>/acesso/` | lab_acesso | `servicos.views_lab.lab_acesso` | GET | ESCRITA = operador, administrador | host |
| `/lab/<int:iid>/<str:acao>/` | lab_operar | `servicos.views_lab.lab_operar` | POST | ESCRITA = operador, administrador | host |
| `/api/lab/estado/` | api_lab_estado | `servicos.views_lab.api_lab_estado` | GET | LEITURA = leitor, operador, administrador | — |
| `/vpn/` | vpn | `servicos.views_vpn.vpn_view` | GET | LEITURA = leitor, operador, administrador | — |
| `/vpn/par/criar/` | vpn_criar | `servicos.views_vpn.vpn_criar` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/vpn/par/<int:pid>/revogar/` | vpn_revogar | `servicos.views_vpn.vpn_revogar` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/vpn/par/<int:pid>/configuracao/` | vpn_baixar | `servicos.views_vpn.vpn_baixar` | GET | ESCRITA = operador, administrador | nobo (padrão) |
| `/vpn/versao/<int:vid>/restaurar/` | vpn_restaurar | `servicos.views_vpn.vpn_restaurar` | POST | ADMIN = administrador | — (administrador: todos) |
| `/api/vpn/estado/` | api_vpn_estado | `servicos.views_vpn.api_vpn_estado` | GET | LEITURA = leitor, operador, administrador | — |
| `/auditoria/` | auditoria | `servicos.views_admin.auditoria_view` | GET | ESCRITA = operador, administrador | todos (sem restrição de escopo) |
| `/usuarios/` | usuarios | `servicos.views_admin.usuarios_view` | GET | ADMIN = administrador | — (administrador: todos) |
| `/servicos/` | base | `servicos.views_base.base_view` | GET | LEITURA = leitor, operador, administrador | — |
| `/servicos/acao/` | base_acao | `servicos.views_base.base_acao` | POST | ESCRITA = operador, administrador | nobo (padrão) |
| `/servicos/config/` | base_config | `servicos.views_base.base_config` | POST | ADMIN = administrador | — (administrador: todos) |
| `/servicos/config/<int:vid>/restaurar/` | base_restaurar | `servicos.views_base.base_restaurar` | POST | ADMIN = administrador | — (administrador: todos) |
| `/api/servicos-base/estado/` | api_base_estado | `servicos.views_base.api_base_estado` | GET | LEITURA = leitor, operador, administrador | — |
