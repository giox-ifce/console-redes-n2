# Módulo Laboratório Virtual sob Demanda (Incremento 3)

## Visão
Desktops Linux criados sob demanda pelo console a partir de uma imagem-base versionada, executando no VirtualBox do host físico e acessados por RDP a partir do Ubuntu cliente. Cenário de aplicação: laboratório padronizado do IFCE Campus Acopiara, com um servidor potente e estações leves. O protótipo roda em um único host e não comprova alta disponibilidade nem capacidade para uma turma.

## Requisitos e rastreabilidade
| ID | Requisito | Componente | Teste | Evidência | Situação |
|---|---|---|---|---|---|
| RF-VDI-01 | Catálogo com imagem Linux versionada (checksum) e 2 perfis | ImagemBase, PerfilVM, lab_catalogo | T-VDI-01 | aba Catálogo | Concluído |
| RF-VDI-02 | Criação automática por clone, com perfil e proprietário | lab.solicitar, executor, agente POST /instancias | T-VDI-01 | evidencias/T-VDI-01.txt | Concluído |
| RF-VDI-03 | Identidade própria (MAC, hostname, machine-id, chaves SSH, certificado RDP, senha) | agente + lab-primeiro-boot (imagem v2) | T-VDI-04 | evidencias/T-VDI-04.txt | Concluído |
| RF-VDI-04 | Consultar, iniciar, desligar e excluir só instâncias do projeto | agente (etiquetas lab/projeto e lab/papel), views_lab | T-VDI-04 | evidencias/T-VDI-04.txt | Concluído |
| RF-VDI-05 | Prontidão real (RDP respondendo), não só VM ligada | lab._subir (concessão Kea + TCP 3389) | T-VDI-01 | T-VDI-01.txt | Concluído |
| RF-VDI-06 | Cota por usuário e reserva de capacidade em transação | lab.solicitar (SQLite IMMEDIATE + trava) | T-VDI-02 | evidencias/T-VDI-02.txt | Concluído |
| RF-VDI-07 | Repetir o pedido não duplica a VM | Tarefa.chave + lab/opid no agente | T-VDI-02 | T-VDI-02.txt | Concluído |
| RF-VDI-08 | Recuperação de provisionamento incompleto e reconciliação após reinício | lab._falhar, lab.reconciliar, executor | T-VDI-03 | evidencias/T-VDI-03.txt | Concluído |
| RF-VDI-09 | Autorização por dono e perfil, com auditoria | views_lab + auditoria | T-VDI-04 | T-VDI-04.txt | Concluído |
| RF-VDI-10 | Indicadores reais do host, distinguindo atribuído de medido | agente /inventario, aba Host | T-VDI-01 | aba Host e capacidade | Concluído |
| RNF-VDI-01 | Agente autenticado, restrito por origem, com timeout e sem shell livre | infra/agente/agente.py | assinatura falsa e rota inválida recusadas | teste do Passo L6c | Concluído |

## Arquitetura
    Ubuntu (Firefox) --HTTP--> Console Django (Debian) <--SQLite--> Executor (processo separado, executor_lab)
                                       |  HTTP + HMAC-SHA256 na host-only 192.168.56.0/24
                                       v
              Agente Python (Windows, 192.168.56.1:8765) --argumentos separados--> VBoxManage.exe
                                       |
              clone vinculado de BASE-LINUX-v1@v2 --> VM LAB-xxxxxxxx (rede interna "lab", IP via Kea)
    Ubuntu (Remmina) --RDP 3389--> desktop Xfce da instância

- Separação console / provisionador / executor: o console admite e registra; o executor processa a fila no banco; o agente executa no host.
- Rede host-only exclusiva console-agente (Debian enp0s9 192.168.56.10, Windows 192.168.56.1). Desktops na rede interna "lab", com DHCP do Kea e DNS 192.168.100.10. NAT só para atualizações.

## Host e capacidade (medido em 01/12/2026)
Intel i5-13420H, 8 núcleos / 12 threads, 23,7 GB RAM, ~33 GB livres em disco, Windows 11, VirtualBox 7.2.16.
Consumo fixo: Debian 2 vCPU/4 GiB + Ubuntu 2 vCPU/4 GiB. Margem para o Windows: ~4 threads e ~6 GiB.
Limite do laboratório: 4 vCPU e 6144 MiB reservados ao mesmo tempo; cota de 1 instância por usuário (inclusive desligada, porque ocupa disco).
Perfis: leve 1 vCPU/2048 MiB (navegador e editor) e padrao 2 vCPU/4096 MiB (programação). vCPU não equivale a núcleo físico.
Teste completo com 3 VMs ativas (Debian, Ubuntu e desktop) executado sem adaptação; houve momentos com 3 desktops ligados ao mesmo tempo (5 VMs ativas).

## Imagem-base
| Versão | Snapshot | SHA-256 | Mudança | Situação |
|---|---|---|---|---|
| v1 | v1 | 5a274caaefae1397566b9e4b1dd7d953dc016a8783b0f4d8737d0e0ba7ab2e93 (BASE-LINUX-v1.vdi) | Debian 13.6 + Xfce + xrdp + Guest Additions 7.2.16 + lab-primeiro-boot | Retirada |
| v2 | v2 | 15c0022ab44f403549b38997ceed31e8a1f5818c207afa3fe39c4703ed17a614 (diferencial do snapshot v2) | certificado RDP regenerado por instância | Ativa |

Receita: ISO debian-13.6.0-amd64-netinst.iso; hostname lab-base; tarefas Xfce + servidor SSH + utilitários; pacotes xrdp, build-essential, dkms, linux-headers e bzip2; Guest Additions do VirtualBox (o módulo vboxvideo não compila no kernel 6.12 e não é necessário); /etc/skel/.xsession com xfce4-session; usuário de manutenção labadmin; serviço lab-primeiro-boot (systemd oneshot, antes da rede e do xrdp); usuário aluno bloqueado e sem sudo na base; limpeza de logs, histórico e cache do apt.
Personalização na 1ª inicialização (guest properties /lab/hostname e /lab/senha, gravadas só pelo host): hostname, /etc/hosts, machine-id, chaves SSH, certificado RDP (make-ssl-cert) e senha do aluno; a senha é apagada das guest properties em seguida. Sem /lab/hostname, a base não se altera (modo manutenção).
Nova versão: natpf1 temporário 127.0.0.1:2223 para a porta 22, iniciar headless, entrar como labadmin, alterar, desligar, snapshot take vN, calcular o SHA-256, ajustar agente.json e publicar com manage.py lab_catalogo. Novas versões valem só para novas instâncias. O disco da base não vai para o Git.

## Agente (contrato)
Autenticação: cabeçalhos X-Lab-Tempo, X-Lab-Nonce (32 hex, uso único) e X-Lab-Assinatura = HMAC-SHA256(segredo, método, caminho, tempo, nonce, sha256 do corpo). Janela de 60 s; nonce repetido é recusado. Origem permitida: 192.168.56.10. Corpo máximo de 8 KiB. Escuta só em 192.168.56.1:8765, com regra de firewall do Windows limitada à origem.

| Operação | Rota | Respostas |
|---|---|---|
| saúde | GET /saude | 200 |
| inventário (host medido + base + instâncias) | GET /inventario | 200 |
| criar (opid, nome, mac, hostname, senha, dono, snapshot, cpus, memoria_mb) | POST /instancias | 201 criada; 200 repetida (mesmo opid); 400 inválido; 409 nome existente, base ligada ou versão diferente; 500 falha (clone parcial removido) |
| consultar | GET /instancias/{nome} | 200; 403 fora do projeto; 404 |
| iniciar (headless) | POST /instancias/{nome}/iniciar | 202; 200 já ligada |
| desligar (ACPI ou forçado) | POST /instancias/{nome}/desligar | 202; 200 já desligada |
| excluir (exige UUID) | DELETE /instancias/{nome} | 200; 409 UUID não confere |

Sem autenticação: 401. Rota inexistente: 404. Timeouts: 60 s por comando do VBoxManage (clone 180 s, exclusão 120 s); no console, 30 a 240 s por chamada. Sem resposta = resultado desconhecido.
O agente só manipula VMs LAB-[A-Z0-9]{6,12} com as etiquetas lab/projeto=console-redes-n2 e lab/papel=instancia. Nunca toca a base, o Debian ou o Ubuntu. Usa a conta do Windows que administra as VMs, chama o VBoxManage com lista de argumentos (sem shell) e um ambiente reduzido. Configuração em infra/agente/agente.json; o segredo fica em %USERPROFILE%\lab-agente\segredo.txt (Windows) e ~/.lab_agente_segredo (Debian), fora do Git.

## Estados e fluxo
solicitada, em criação, iniciando, disponível, desligada, falha, em exclusão e excluída. Cada transição e cada anotação (agente indisponível, reconciliação, executor reiniciado) ficam em EventoInstancia.
1. Admissão (lab.solicitar), numa transação SQLite IMMEDIATE com trava em CapacidadeLab: cota, capacidade, criação da instância (MAC 08:00:27 único, opid, hostname lab-opid, senha aleatória cifrada com Fernet e chave em ~/.lab_chave) e da Tarefa (chave de idempotência do formulário).
2. Executor (manage.py executor_lab, processo separado): uma tarefa por vez; reconcilia com o host a cada 15 s.
3. Criação: clone vinculado do snapshot publicado, CPU/RAM/rede/MAC, etiquetas, guest properties e início headless.
4. Prontidão: IP pela concessão ativa do Kea para o MAC e TCP 3389 respondendo. Só então "disponível" e os dados de acesso liberados ao dono (página sem cache; cada revelação é auditada).
5. Falha: remove apenas o clone daquela operação (confere lab/opid) e libera a reserva.
6. Timeout ou agente indisponível: "resultado desconhecido"; quando o agente responde, a reconciliação reenfileira (o agente reconhece o opid e não clona de novo).
7. Reconciliação: disponível com VM desligada no host vira "desligada"; VM inexistente só vira "falha" com 404 confirmado; VMs do projeto sem registro no banco aparecem como órfãs.

## Política de dados (persistência)
O desktop é persistente até a exclusão. Desligar preserva o disco e os arquivos do usuário e libera CPU/RAM; o disco continua ocupado. Excluir remove o disco da instância (com confirmação explícita). O logout não apaga dados. A exclusão confere o UUID e nunca alcança a base nem outras VMs.

## Autorização
Solicitar, iniciar e acessar: o dono (operador ou administrador). Desligar e excluir: o dono ou um administrador. Leitor: só consulta. Outro usuário: 403 com auditoria.

## Testes e resultados
- Automatizados: manage.py test servicos.tests_lab (cota, capacidade, repetição, criação até disponível, falha com remoção do clone, outro usuário negado, leitor negado, reconciliação).
- T-VDI-01: LAB-EF20B086 criada pelo console (perfil leve), prontidão em 93 s, acessada pelo Remmina/RDP do Ubuntu; dentro da sessão: hostname próprio, 1 vCPU, 1,9 GiB, IP 192.168.100.101 pelo Kea, xrdp ativo, machine-id próprio.
- T-VDI-02: cota recusada; dois pedidos "padrao" simultâneos com capacidade para um: um admitido e um recusado; repetição com a mesma chave sem nova VM; pedido "leve" recusado por memória. A 1ª execução revelou um falso negativo da reconciliação, corrigido para exigir 404 confirmado.
- T-VDI-03: executor interrompido durante a inicialização, resultado desconhecido, reconciliado e concluído sem VM duplicada; agente parado durante o pedido: a conexão aguardou e completou quando o agente voltou.
- T-VDI-04: outro usuário negado e auditado; exclusões pelo dono e pelo administrador preservaram a base e as demais VMs; identidade v2 com certificado RDP próprio (CN=lab-57b45c35) e v1 com certificado herdado (CN=lab-base), o que motivou a v2.
- Tempo até a prontidão: 90 a 103 s.

## Limitações
- Um único host físico; sem alta disponibilidade nem migração. Testadas até 3 sessões de desktop ao mesmo tempo.
- Acesso só por cliente RDP (Remmina); acesso pelo navegador (Guacamole) não implementado.
- Painel ainda em HTTP (runserver); o HTTPS entra no módulo de segurança.
- Instâncias existentes não são atualizadas para novas versões da imagem.
