import configparser

from onionrouter.lookups import OnionServiceLookup


class DummyAnswer:
    def __init__(self, target):
        self.target = target

    def __str__(self):
        return str(self.target)


def make_config():
    cfg = configparser.ConfigParser()
    cfg.read_dict({
        "RESOLVER": {"resolver_ip": "127.0.0.1", "resolver_port": "53", "tcp": "True"},
        "DNS": {"srv_record": "_onion-mx._tcp."},
    })
    return cfg


def test_is_onion():
    assert OnionServiceLookup.is_onion("abc1234567.onion.") is True
    assert OnionServiceLookup.is_onion("abc1234567.onion") is False
    assert OnionServiceLookup.is_onion("mail.example.com.") is False


def test_map_answers_filters_non_onion():
    lookup = OnionServiceLookup(make_config())

    answers = [
        DummyAnswer("valid.onion."),
        DummyAnswer("example.net."),
        DummyAnswer("another.onion."),
    ]
    filtered = lookup._map_answers(answers)
    assert filtered == ("valid.onion.", "another.onion.")


def test_craft_output():
    answers = ["abc.onion.", "def.onion."]
    output = OnionServiceLookup._craft_output(answers)
    assert output == ("abc.onion", "def.onion")

    empty_output = OnionServiceLookup._craft_output([])
    assert empty_output == ()


def test_lookup_successful(monkeypatch):
    lookup = OnionServiceLookup(make_config())

    def mock_resolve(record, rdtype, tcp=True):
        assert record == "_onion-mx._tcp.example.com"
        assert rdtype == "SRV"
        return [DummyAnswer("xyz123.onion.")]

    monkeypatch.setattr(lookup.resolver, "resolve", mock_resolve)
    res = lookup.lookup("example.com")
    assert res == ("xyz123.onion",)


def test_lookup_properties():
    lookup = OnionServiceLookup(make_config())
    assert lookup.srv_record == "_onion-mx._tcp."
    assert lookup.use_tcp is True
