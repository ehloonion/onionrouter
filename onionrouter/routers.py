from abc import ABC, abstractmethod

from dns import exception as dnsexception
from dns import resolver as dnsresolver

from onionrouter.config_handlers import load_yamls


class PostfixRerouter(ABC):
    def __init__(self, config):
        self.config = config

    @property
    def reroute_service(self):
        return self.config.get("REROUTE", "onion_transport")

    @abstractmethod
    def reroute(self, answers):
        return tuple(f"200 {self.reroute_service}:[{x}]" for x in answers)


class LazyPostfixRerouter(PostfixRerouter):
    def __init__(self, config, yaml_path):
        super().__init__(config)
        self.mappings_path = yaml_path
        self.static_mappings = {}

    def _setup_static_mappings(self):
        for (key, vals) in load_yamls(self.mappings_path).items():
            self.static_mappings.update({x.upper(): key for x in vals})

    def _lazy(self, domain):
        mapping = self.static_mappings.get(domain.upper())
        return (mapping,) if mapping else ()

    def reroute(self, domain):
        if not self.static_mappings:
            self._setup_static_mappings()
        return super().reroute(self._lazy(domain))


class OnionPostfixRerouter(PostfixRerouter):
    def __init__(self, config, onion_resolver):
        super().__init__(config)
        self.onion_resolver = onion_resolver

    def reroute(self, domain):
        try:
            return super().reroute(
                self.onion_resolver.lookup(domain))
        except (dnsexception.Timeout, dnsresolver.NoNameservers) as err:
            return (f"400 DNS lookup failed: {err or 'temporary failure'}",)
        except dnsexception.DNSException as err:
            return ("500 {}".format(str(err) or "Not found"),)
