# Casos de uso

```mermaid
flowchart LR
  A((Administrador)) --- UC1[UC-01 Entrar no console]
  O((Operador)) --- UC1
  L((Leitor)) --- UC1
  L --- UC2[UC-02 Consultar estados e históricos]
  O --- UC3[UC-03 Alterar registro DNS]
  O --- UC4[UC-04 Criar reserva DHCP]
  O --- UC5[UC-05 Solicitar e acessar VM do laboratório]
  O --- UC6[UC-06 Operar a VPN entre redes]
  O --- UC7[UC-07 Iniciar/parar/reiniciar serviço da base]
  A --- UC8[UC-08 Alterar configuração de serviço]
  A --- UC9[UC-09 Restaurar versão anterior]
  A --- UC10[UC-10 Consultar auditoria]
  A --- UC11[UC-11 Gerenciar usuários e escopo]
  A --- UC12[UC-12 Recuperar o SSH parado]
```

O administrador herda todos os casos do operador; o operador herda os do leitor.

## UC-01 Entrar no console
- **Ator:** qualquer usuário. **Pré-condição:** conta ativa.
- **Fluxo principal:** acessa `https://console.empresa.test` → informa usuário e senha → console cria sessão e registra `login` na auditoria → exibe o painel conforme o perfil.
- **Alternativos:** senha errada → mensagem genérica e falha auditada; 5 falhas em 15 min → **HTTP 429** "bloqueado temporariamente"; 15 min sem atividade ou 8 h de sessão → volta ao login.

## UC-02 Consultar estados e históricos
- **Ator:** leitor (ou superior). Consulta DNS, DHCP, laboratório, VPN e serviços da base; estados atualizam a cada 5 s; após 3 ciclos sem resposta aparece "Dados desatualizados".

## UC-03 Alterar registro DNS
- **Ator:** operador com escopo `nobo`.
- **Fluxo:** escolhe registro → informa novo valor → console valida (nome, tipo, IP, duplicidade) → confirmação com servidor, zona e consequência → script gera a zona, valida com `named-checkzone`, guarda a anterior e recarrega → consulta de confirmação → nova versão e auditoria.
- **Exceção:** validação ou confirmação falha → zona anterior restaurada, versão registrada como falha.

## UC-04 Criar reserva DHCP
- **Ator:** operador (`nobo`). MAC e IP validados (formato, faixa, conflitos) → configuração do Kea validada como `_kea` → aplicada com cópia anterior → versão e auditoria. Restauração de versão disponível.

## UC-05 Solicitar e acessar VM do laboratório
- **Ator:** operador com escopo `host`.
- **Fluxo:** escolhe perfil e imagem ativa → console verifica cota (1 por usuário) e capacidade (4 vCPU / 6144 MiB) → cria `Tarefa` → executor chama o agente Windows (HMAC) → clone vinculado criado e ligado → VM recebe IP pelo DHCP e publica-o por *guest property* → usuário abre o acesso RDP (Remmina/xrdp) com credencial própria.
- **Exceção:** agente sem resposta → tarefa **desconhecida** e reconciliação (só conclui inexistência com 404 confirmado).

## UC-06 Operar a VPN entre redes (incremento exclusivo)
- **Ator:** operador (`nobo`). Vê estado do túnel (handshake, bytes, pares), ativa/desativa e aplica versões de pares; política nftables limita o tráfego entre as redes. Detalhes em [modulos/vpn.md](modulos/vpn.md).

## UC-07 Iniciar, parar ou reiniciar serviço da base
- **Ator:** operador (`nobo`).
- **Fluxo:** clica na ação → confirmação (servidor, serviço, ação, consequência) → tarefa idempotente → script executa e **verifica** estado e porta → mensagem "Concluído e verificado" ou "Falha".
- **Regras:** parar o Apache é recusado (publica o console); só uma operação por serviço por vez.

## UC-08 Alterar configuração de serviço
- **Ator:** administrador. Informa valor dentro da faixa → validação no console **e** no script → cópia da anterior → validação pela ferramenta do serviço (`postfix check`, `doveconf`, `sshd -t`) → recarga → confirmação do valor efetivo e da porta → versão `aplicada`; senão rollback e versão `recusada`/`falha`.

## UC-09 Restaurar versão anterior
- **Ator:** administrador (DNS, DHCP, configurações da base). Escolhe a versão → mesmo fluxo de validação e aplicação → nova versão com origem "restaurar versão #N".

## UC-10 Consultar auditoria
- **Ator:** operador ou administrador (todos os escopos). Filtra por usuário, recurso, ação, resultado e período. Eventos não podem ser alterados nem excluídos pela aplicação.

## UC-11 Gerenciar usuários e escopo
- **Ator:** administrador. Cria/desativa usuários, define perfil (grupo) e servidores do escopo.

## UC-12 Recuperar o SSH parado
- **Ator:** operador (`nobo`).
- **Fluxo:** ao parar o SSH, o script arma um religamento automático em 180 s; o painel continua lendo o estado do SSH pelo **canal local** (independente do SSH) e o operador clica em **Iniciar**, que desarma o religamento. Se nada for feito, o SSH volta sozinho.
