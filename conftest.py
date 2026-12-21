import configparser
import io

import pytest

from onionrouter import config_handlers, rerouter

config = """
[RESOLVER]
resolver_ip: 127.0.0.1
resolver_port: 53
tcp: True

[DOMAIN]
hostname: example.com, example.net

[DNS]
srv_record: _onion-mx._tcp.

[REROUTE]
onion_transport: smtptor

[IGNORED]
domains: ignored.example.com, ignored2.example.com
"""


@pytest.fixture(scope="session", name="dummy_config")
def fixture_config():
    return config


@pytest.fixture(scope="function", name="dummy_onionrouter")
def fixture_onionrouter(monkeypatch, dummy_config):
    monkeypatch.setattr(
        config_handlers, "get_conffile",
        lambda *args, **kwargs: rerouter.OnionRouter.ref_config)
    custom_config = configparser.ConfigParser()
    custom_config._read(io.StringIO(dummy_config), None)
    monkeypatch.setattr(config_handlers, "config_reader",
                        lambda *args: custom_config)
    return rerouter.OnionRouter("nothing?")

