import configparser

import dns.resolver

from onionrouter.routers import LazyPostfixRerouter, OnionPostfixRerouter


def make_config():
    cfg = configparser.ConfigParser()
    cfg.read_dict({
        "REROUTE": {"onion_transport": "smtptor"}
    })
    return cfg


def test_lazy_postfix_rerouter_with_static_yaml(tmp_path):
    map_file = tmp_path / "map.yml"
    map_file.write_text(
        "'target.onion':\n"
        "  - 'example.com'\n"
    )
    rerouter = LazyPostfixRerouter(make_config(), str(tmp_path))
    result = rerouter.reroute("example.com")
    assert result == ("200 smtptor:[target.onion]",)

    unmapped = rerouter.reroute("example.org")
    assert unmapped == ()


class FakeLookup:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    def lookup(self, domain):
        if self.error is not None:
            raise self.error
        return self.result


def test_onion_lookup_timeout_is_temporary():
    rerouter = OnionPostfixRerouter(
        make_config(),
        FakeLookup(error=dns.resolver.LifetimeTimeout()),
    )
    result = rerouter.reroute("example.org")
    assert len(result) == 1
    assert result[0].startswith("400 ")
    assert "\n" not in result[0]


def test_onion_lookup_no_nameservers_is_temporary():
    rerouter = OnionPostfixRerouter(
        make_config(),
        FakeLookup(error=dns.resolver.NoNameservers()),
    )
    result = rerouter.reroute("example.org")
    assert result[0].startswith("400 ")


def test_onion_lookup_nxdomain_is_not_found():
    rerouter = OnionPostfixRerouter(
        make_config(),
        FakeLookup(error=dns.resolver.NXDOMAIN()),
    )
    result = rerouter.reroute("missing.example")
    assert result[0].startswith("500 ")


def test_onion_lookup_no_answer_is_not_found():
    rerouter = OnionPostfixRerouter(
        make_config(),
        FakeLookup(error=dns.resolver.NoAnswer()),
    )
    result = rerouter.reroute("plain.example")
    assert result[0].startswith("500 ")


def test_onion_lookup_success_returns_transport():
    rerouter = OnionPostfixRerouter(
        make_config(),
        FakeLookup(result=("abc.onion",)),
    )
    assert rerouter.reroute("onion.example") == ("200 smtptor:[abc.onion]",)
