# ADR-005 – Controle do SSH por canal local independente

**Status:** aceita · **Data:** 04/12/2026

## Contexto
O console executa ações no nobo via SSH (`consolessh` + `sudo -n` em scripts fixos). A seção 6 do enunciado exige que o painel controle também o próprio SSH. Usar o SSH para parar ou reconfigurar o SSH cria dependência circular: um erro deixa o servidor inalcançável pelo painel.

## Opções consideradas
1. **Somente SSH** — simples, mas parar o sshd corta o único canal; descartada.
2. **Agente HTTP local com privilégios** — novo serviço exposto, mais superfície de ataque; descartada.
3. **Canal local por `sudo` restrito a um script** + religamento automático armado — o console já roda no mesmo servidor; uma regra sudo para um único script fixo mantém o menor privilégio.

## Decisão
Opção 3. Operações sobre `ssh` usam `subprocess.run(['sudo','-n','/usr/local/sbin/console-servico',…])`. Ao parar o SSH, o script arma `systemd-run --on-active=180 systemctl start ssh`. A diretiva `NoNewPrivileges=yes` foi removida de `console-n2.service`, pois impediria o `sudo`.

## Consequências
- (+) O painel continua vendo e religando o SSH mesmo com o sshd parado; recuperação automática em 3 min mesmo se o painel falhar.
- (+) Alterações de `MaxAuthTries` são confirmadas com nova conexão SSH real.
- (−) O processo web pode executar esse script como root: mitigado pela validação dupla de argumentos, lista fechada de unidades/parâmetros e faixas, e pela auditoria.
- (−) Perde-se o endurecimento `NoNewPrivileges`; mantidos usuário sem privilégios, escuta só em loopback e demais restrições do serviço.
