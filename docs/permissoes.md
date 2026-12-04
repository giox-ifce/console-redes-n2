# Matriz de permissões

Perfis são **grupos** do Django (`administrador`, `operador`, `leitor`); superusuário equivale a administrador. Operadores só escrevem nos **servidores do seu escopo** (`Servidor.operadores`): `nobo` (Debian: DNS, DHCP, VPN, serviços da base) e `host` (Windows/VirtualBox: laboratório). Toda negação gera **403** e um evento `acesso / negado` na auditoria com método, caminho e motivo.

| Funcionalidade | Leitor | Operador (escopo `nobo`) | Operador (escopo `host`) | Administrador |
|---|:-:|:-:|:-:|:-:|
| Entrar, ver painel e estados | ✔ | ✔ | ✔ | ✔ |
| DNS: consultar registros e versões | ✔ | ✔ | ✔ | ✔ |
| DNS: criar/alterar/excluir registro | – | ✔ | – | ✔ |
| DNS: restaurar versão | – | – | – | ✔ |
| DHCP: consultar reservas e versões | ✔ | ✔ | ✔ | ✔ |
| DHCP: criar/alterar/excluir reserva | – | ✔ | – | ✔ |
| DHCP: restaurar versão | – | – | – | ✔ |
| Laboratório: consultar | ✔ | ✔ | ✔ | ✔ |
| Laboratório: solicitar/ligar/desligar/destruir VM | – | – | ✔ (próprias, cota 1) | ✔ |
| VPN: consultar estado | ✔ | ✔ | ✔ | ✔ |
| VPN: operar túnel e pares (revogar, baixar configuração) | – | ✔ | – | ✔ |
| VPN: restaurar versão | – | – | – | ✔ |
| Serviços da base: estado, fila e logs | ✔ | ✔ | ✔ | ✔ |
| Serviços da base: iniciar/parar/reiniciar | – | ✔ | – | ✔ |
| Serviços da base: alterar/restaurar configuração | – | – | – | ✔ |
| Parte 1: alterar/restaurar hostname por SSH | – | – | – | ✔ |
| Auditoria (todos os servidores) | – | ✔ | ✔ | ✔ |
| Usuários, perfis e escopos | – | – | – | ✔ |

**Implementação.** Decorador `papel_requerido(*papeis, servidor=…)` em `servicos/permissoes.py`:
- `LEITURA` = leitor, operador, administrador; `ESCRITA` = operador, administrador; `ADMIN` = administrador;
- `servidor` padrão `nobo`; views do laboratório usam `servidor='host'`; `servidor='*'` (auditoria: operador e administrador, sem restrição de escopo) e páginas de leitura não exigem escopo.

**Em caso de divergência, vale a tabela gerada.** A conferência linha a linha com o código está em [gerado/rotas-e-permissoes.md](gerado/rotas-e-permissoes.md) (extraída dos decoradores de cada view).

**Privilégio no sistema operacional.**

| Conta | Pode | Não pode |
|---|---|---|
| `consolessh` (SSH, chave dedicada) | `sudo -n` apenas em `console-hostname`, `console-dns`, `console-dhcp`, `console-vpn`, `console-servico` | shell root, outros comandos, senha |
| `giovanni` (processo do console) | `sudo -n /usr/local/sbin/console-servico` (canal local, ver ADR-005) | demais comandos sem senha |
