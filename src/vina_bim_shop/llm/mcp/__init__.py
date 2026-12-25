"""The two allowlisted streamable-HTTP MCP contract servers."""

from mcp.server.transport_security import TransportSecuritySettings


def private_transport(service: str) -> TransportSecuritySettings:
    hosts = ["127.0.0.1", "localhost", "[::1]", service,
             f"{service}.edai2.svc.cluster.local", "edai2-private-gateway.edai2.svc.cluster.local"]
    return TransportSecuritySettings(allowed_hosts=[value for host in hosts for value in (host, f"{host}:*")])
