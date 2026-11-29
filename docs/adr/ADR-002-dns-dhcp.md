# ADR-002 – DNS e DHCP
Contexto: substituir o /etc/hosts por resolução real e administrar endereços dos clientes.
DNS – alternativas: BIND 9, Unbound+NSD, dnsmasq. Escolha: BIND 9 (named-checkzone, rndc reload por zona, autoritativo + recursivo restrito).
Modelo: o banco do console é a fonte; o arquivo de zona é gerado inteiro a cada versão, o que simplifica restauração e comparação.
DHCP – alternativas: Kea, isc-dhcp-server (descontinuado), dnsmasq. Escolha: Kea (detalhado no módulo DHCP).
Consequência: edições manuais nos arquivos de zona são sobrescritas pelo console.
