# Testes automatizados (gerado do código)

Gerado por `docs/ferramentas/gerar_docs.py`.
Total de métodos de teste: **39**.


## tests.py (0)


## tests_base.py (3)

- `test_ciclo_de_vida_verificado`
- `test_configuracao_validada_e_versionada`
- `test_permissoes`

## tests_dhcp.py (7)

- `test_normaliza`
- `test_invalidas`
- `test_duplicidade`
- `test_configuracao_segura`
- `test_concessoes_e_conflito`
- `test_sucesso_idempotencia_e_recusa`
- `test_leitor_negado`

## tests_dns.py (10)

- `test_a_valido_normalizado`
- `test_entradas_invalidas`
- `test_destino_relativo`
- `test_conflitos`
- `test_gerar`
- `test_sucesso_e_idempotencia`
- `test_recusa_preserva_versao_valida`
- `test_timeout_bloqueia_e_reconcilia`
- `test_leitor_nao_altera_e_tentativa_auditada`
- `test_auditoria_imutavel`

## tests_lab.py (8)

- `test_cota_por_usuario`
- `test_capacidade_nao_excede`
- `test_repeticao_nao_duplica`
- `test_criacao_ate_disponivel`
- `test_falha_remove_clone_e_libera_reserva`
- `test_outro_usuario_negado`
- `test_leitor_nao_solicita`
- `test_reconciliacao_retoma_tarefa`

## tests_seguranca.py (5)

- `test_limite_de_tentativas`
- `test_sessao_expira_sem_executar_acao`
- `test_escopo_do_operador`
- `test_matriz_auditoria_usuarios_e_configuracao`
- `test_csrf`

## tests_vpn.py (6)

- `test_chaves_wireguard`
- `test_validacao`
- `test_bloco`
- `test_criar_baixar_uma_vez_e_revogar`
- `test_recusa_nao_cria_par`
- `test_leitor_e_outro_usuario_negados`
