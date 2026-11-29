# Módulo DNS interno (BIND 9)

## Requisitos e rastreabilidade
| ID | Requisito | Componente | Teste | Evidência | Situação |
|---|---|---|---|---|---|
| RF-DNS-01 | Zona direta empresa.test (SOA/NS, A site/correio/console, MX) | /etc/bind/zonas/db.empresa.test | T-DNS-01 | evidencias/T-DNS-01.txt | Concluído |
| RF-DNS-02 | Zona reversa com PTR do servidor | /etc/bind/zonas/db.192.168.100 | dig -x | evidencias/T-DNS-01.txt | Concluído |
| RF-DNS-03 | Listar, criar, alterar e remover registros pelo console | servicos/views_dns.py, dns.py | T-DNS-01 | T-DNS-01.txt + auditoria | Concluído |
| RF-DNS-04 | Validar nome, tipo, valor, duplicidade e conflito CNAME | dns.normalizar / dns.verificar | T-DNS-02, tests_dns.py | T-DNS-02.txt | Concluído |
| RF-DNS-05 | Versão anterior, restauração, serial e confirmação da carga | DnsVersao + console-dns aplicar | T-DNS-02 | T-DNS-02.txt | Concluído |
| RNF-DNS-01 | Recursão só para 192.168.100.0/24 e localhost | named.conf.options (acl lab) | revisão de configuração | — | Concluído |
| RNF-DNS-02 | Console sem root e sem comando livre | remoto.py + sudoers console-dns | revisão + testes | infra/sudoers | Concluído |

## Configuração
- BIND 9.20 no Debian 13 (nobo, 192.168.100.10); escuta 127.0.0.1 e 192.168.100.10, porta 53 UDP/TCP; IPv6 desligado.
- acl lab; allow-query e allow-recursion = lab; allow-transfer none; forward only para 10.0.2.3 (DNS do NAT do VirtualBox).
- Zonas em /etc/bind/zonas (root:bind 644). Após a importação inicial (manage.py dns_inicial), o banco do console é a fonte dos registros.

## Fluxo de alteração
1. Backend autentica, autoriza (operador/administrador; restaurar só administrador) e valida.
2. Cria Tarefa com chave de idempotência; recusa se houver tarefa DNS em execução ou com resultado desconhecido.
3. Gera a zona inteira com novo serial (AAAAMMDDnn) e grava DnsVersao pendente.
4. SSH (consolessh, host verificado) executa sudo -n /usr/local/sbin/console-dns aplicar <zona> <serial>, zona pela entrada padrão.
5. Script recusa $INCLUDE/$GENERATE e arquivos > 64 KiB, valida com named-checkzone e serial, guarda o arquivo anterior, instala, rndc reload e confirma com dig SOA.
6. Só com "OK serial=N" o banco passa a refletir a versão. Falha na confirmação: arquivo anterior restaurado (código 4). Conteúdo recusado: nada aplicado (código 3).
7. Timeout: estado desconhecido; reconciliação compara serial servido e esperado antes de nova alteração.

## Interface
Abas Resumo (polling de 5 s, dados desatualizados após 3 falhas, teste de consulta), Registros, Versões e tarefas, Logs (filtro e paginação). Ações exigem confirmação com servidor, serviço e consequência.

## Cliente Ubuntu
NetworkManager, conexão lab-static: ipv4.dns 192.168.100.10, dns-search empresa.test, ignore-auto-dns yes. Entradas *.empresa.test retiradas do /etc/hosts (backup /etc/hosts.bak-n2).
Reversão: sudo cp /etc/hosts.bak-n2 /etc/hosts; sudo nmcli con mod lab-static ipv4.dns "" ipv4.dns-search "" ipv4.ignore-auto-dns no; sudo nmcli con up lab-static

## Testes
- Automatizados: python manage.py test servicos.tests_dns (10 testes).
- T-DNS-01: registro intranet criado pelo console e visto no Ubuntu (dig, getent, curl HTTP 200).
- T-DNS-02: valor 999.1.1.1 recusado; versão 2026112901 restaurada (serial 2026112903); NXDOMAIN para intranet e inexistente; site preservado.

## Limitações
- Polling de estado não é auditado a cada ciclo; consultas de página são.
- Auditoria protegida pela aplicação, não contra administrador do banco/sistema.
- Painel ainda em HTTP (runserver --insecure); HTTPS no módulo de segurança.
