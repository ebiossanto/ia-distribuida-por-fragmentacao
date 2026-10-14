"""Canais experimentais do NCAP — sempre atrás de autorização explícita.

Não fazem parte do protocolo nem do núcleo: são ferramentas de laboratório
para transporte alternativo entre hosts que o operador declara. Nenhum canal
funciona sem ``ChannelAuthorization`` nomeado e auditado.

Uso::

    from ncap_p0.channels import ChannelAuthorization, steganography

    auth = ChannelAuthorization(
        operator="Euzébio Soares",
        purpose="laboratório: medir perda em canal oculto entre duas máquinas da bancada",
        allow_steganography=True,
        scan_targets=("127.0.0.1",),
        scan_ports=(8080,),
        allow_network_scan=True,
    )
    steganography.embed(envelope, "entrada.png", "saida.png", auth)
"""

from .authorization import (ChannelAuthorization, ChannelAuthorizationError,
                            normalize_target, MAX_SCAN_HOSTS, MAX_SCAN_PORTS,
                            MAX_ICMP_PEERS)

__all__ = [
    "ChannelAuthorization",
    "ChannelAuthorizationError",
    "normalize_target",
    "MAX_SCAN_HOSTS",
    "MAX_SCAN_PORTS",
    "MAX_ICMP_PEERS",
]
