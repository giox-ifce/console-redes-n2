# ADR-004 – Serviço exclusivo: VPN entre redes com WireGuard
Contexto: interligar a rede de uma filial à rede de serviços da sede com canal cifrado, provisionamento e revogação pelo console e política entre sub-redes.
Alternativas: OpenVPN (TLS, espaço de usuário, configuração extensa), IPsec com strongSwan (padrão de mercado, configuração complexa) e WireGuard (no kernel, chaves Curve25519, poucos parâmetros).
Decisão: WireGuard (wg-quick@wg0), com política de encaminhamento em nftables. Sede e filial simuladas por namespaces de rede, sem VMs adicionais.
Justificativa: configuração pequena e validável (wg-quick strip), alteração sem derrubar o túnel (wg syncconf), estado consultável (wg show dump), chaves curtas geradas no próprio console. Namespaces dão duas sub-redes reais sem consumir memória de outra VM.
Consequências: não há autenticação de usuário além da chave do par (adequado para site a site); a chave privada do par precisa ser entregue uma única vez e não fica armazenada; o desempenho no laboratório fica limitado pela placa emulada do VirtualBox (ver o experimento).
