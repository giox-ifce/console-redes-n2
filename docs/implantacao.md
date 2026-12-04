# Implantação, versões, backup e rollback

## 1. Versão entregue
| Item | Valor |
|---|---|
| Repositório | `git@github.com:giox-ifce/console-redes-n2.git` |
| Tag | `entrega-final-n2` |
| Commit | ver `git rev-list -n1 entrega-final-n2` (registrado também no [checklist](checklist-conformidade.md)) |
| Python / Django | 3.13 / 6.1.3 (demais pacotes fixados em `requirements.txt`) |
| Sistema | Debian 13 (nobo), VirtualBox 7.2.16 (host Windows) |

## 2. Implantação a partir de um clone limpo (Debian nobo)
Pré-requisitos: VMs e redes conforme [infraestrutura.md](infraestrutura.md) e pacotes do item 4.1.6 instalados.

```bash
# 2.1 Código e ambiente Python
git clone git@github.com:giox-ifce/console-redes-n2.git ~/console_redes
cd ~/console_redes && git checkout entrega-final-n2
python3 -m venv ~/venv && ~/venv/bin/pip install -r requirements.txt

# 2.2 Segredos e configuração (fora do Git)
sudo install -d -m 750 -o root -g giovanni /etc/console-n2 /etc/console-n2/tls
python3 -c "import secrets;print('SECRET_KEY='+secrets.token_urlsafe(50))" | sudo tee /etc/console-n2/console.env >/dev/null
echo 'CONSOLE_HTTPS=1' | sudo tee -a /etc/console-n2/console.env >/dev/null
sudo chmod 640 /etc/console-n2/console.env
sudo openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
  -subj "/CN=console.empresa.test" -addext "subjectAltName=DNS:console.empresa.test" \
  -keyout /etc/console-n2/tls/console.key -out /etc/console-n2/tls/console.crt
sudo chmod 600 /etc/console-n2/tls/console.key
# segredos do laboratório: copie o mesmo valor para %USERPROFILE%\lab-agente\segredo.txt no Windows
python3 -c "import secrets;print(secrets.token_hex(32))" > ~/.lab_agente_segredo
python3 -c "import secrets;print(secrets.token_urlsafe(32))" > ~/.lab_chave
chmod 600 ~/.lab_agente_segredo ~/.lab_chave

# 2.3 Conta de serviço SSH com chave dedicada e host verificado
sudo adduser --disabled-password --gecos "" consolessh
ssh-keygen -t ed25519 -N "" -f ~/.ssh/console_n2
sudo install -d -m 700 -o consolessh -g consolessh /home/consolessh/.ssh
sudo install -m 600 -o consolessh -g consolessh ~/.ssh/console_n2.pub /home/consolessh/.ssh/authorized_keys
ssh-keyscan -t ed25519 192.168.100.10 > ~/.ssh/known_hosts_console

# 2.4 Scripts privilegiados e regras sudo
for s in infra/scripts/console-* infra/scripts/vpn-redes; do sudo install -m 755 -o root -g root "$s" /usr/local/sbin/; done
for f in infra/sudoers/*; do sudo visudo -cf "$f" && sudo install -m 440 -o root -g root "$f" /etc/sudoers.d/; done

# 2.5 Banco, dados iniciais e estáticos
set -a; . /etc/console-n2/console.env; set +a
~/venv/bin/python manage.py migrate
~/venv/bin/python manage.py shell -c "from django.contrib.auth.models import Group; from servicos.models import Servidor; [Group.objects.get_or_create(name=n) for n in ('administrador','operador','leitor')]; Servidor.objects.get_or_create(nome='nobo', defaults={'endereco':'192.168.100.10'}); Servidor.objects.get_or_create(nome='host', defaults={'endereco':'192.168.56.1'})"
~/venv/bin/python manage.py createsuperuser
~/venv/bin/python manage.py dns_inicial
~/venv/bin/python manage.py dhcp_inicial
~/venv/bin/python manage.py lab_catalogo
sudo install -d -o giovanni /var/www/console-n2/static && ~/venv/bin/python manage.py collectstatic --noinput

# 2.6 Serviços systemd e Apache
sudo cp infra/systemd/*.service /etc/systemd/system/
sudo install -D -m 644 infra/systemd/kea-dhcp4-server-espera-enp0s8.conf /etc/systemd/system/kea-dhcp4-server.service.d/espera-enp0s8.conf
sudo cp infra/config/apache-console-n2.conf /etc/apache2/sites-available/console-n2.conf
sudo a2enmod ssl proxy proxy_http headers && sudo a2ensite console-n2
sudo systemctl daemon-reload
sudo systemctl enable --now console-n2 console-n2-executor vpn-redes vpn-sede-web
sudo systemctl reload apache2

# 2.7 Verificação
~/venv/bin/python manage.py test servicos
curl -sk -o /dev/null -w '%{http_code}\n' https://console.empresa.test/accounts/login/   # 200
```
Windows: instalar o agente conforme [infraestrutura.md §4.3](infraestrutura.md#43-host-windows). Módulos com etapas próprias (zona BIND, Kea, WireGuard): seguir a seção "Implantação" de cada documento em [modulos/](modulos/).

## 3. Atualização de versão
```bash
cd ~/console_redes && git fetch --tags && git checkout <nova-tag>
~/venv/bin/pip install -r requirements.txt
~/venv/bin/python manage.py migrate && ~/venv/bin/python manage.py collectstatic --noinput
sudo install -m 755 infra/scripts/console-* /usr/local/sbin/
sudo systemctl restart console-n2 console-n2-executor
```
Sempre fazer **backup antes** (item 4).

## 4. Backup
```bash
D=~/backups/$(date +%F-%H%M); mkdir -p "$D"
python3 -c "import sqlite3,sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))" ~/console_redes/db.sqlite3 "$D/db.sqlite3"
sudo tar czf "$D/etc.tgz" /etc/console-n2 /etc/bind /etc/kea /etc/wireguard /etc/nftables* \
  /etc/vsftpd.conf /etc/postfix/main.cf /etc/dovecot/conf.d/99-console.conf /etc/ssh/sshd_config.d \
  /etc/sudoers.d/console-* /var/lib/console-servico 2>/dev/null
cp ~/.lab_agente_segredo ~/.lab_chave "$D/" && chmod -R go-rwx "$D"
git -C ~/console_redes rev-parse HEAD > "$D/commit.txt"
```
O backup contém segredos: guardar fora do repositório e fora das VMs de teste.

## 5. Rollback
```bash
sudo systemctl stop console-n2 console-n2-executor
cd ~/console_redes && git checkout <tag-anterior>
cp ~/backups/<data>/db.sqlite3 ~/console_redes/db.sqlite3
sudo install -m 755 infra/scripts/console-* /usr/local/sbin/
sudo systemctl start console-n2 console-n2-executor
```
Configurações dos serviços: cada módulo já mantém a anterior e oferece **Restaurar** pelo painel; em último caso, extrair `etc.tgz` do backup e recarregar o serviço.
