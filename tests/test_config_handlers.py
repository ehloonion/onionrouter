import os

from onionrouter import config_handlers
from onionrouter.rerouter import OnionRouter


def test_load_yamls_single_file(tmp_path):
    yaml_file = tmp_path / "map.yml"
    yaml_file.write_text(
        "'xyz123456789.onion':\n"
        "  - 'example.org'\n"
        "  - 'example.net'\n"
    )
    mapping = config_handlers.load_yamls(str(yaml_file))
    assert mapping == {
        "xyz123456789.onion": ["example.org", "example.net"]
    }


def test_load_yamls_directory(tmp_path):
    file1 = tmp_path / "map1.yml"
    file1.write_text(
        "'srv1.onion':\n"
        "  - 'example.com'\n"
    )
    file2 = tmp_path / "map2.yml"
    file2.write_text(
        "'srv2.onion':\n"
        "  - 'example.org'\n"
    )
    mapping = config_handlers.load_yamls(str(tmp_path))
    assert mapping == {
        "srv1.onion": ["example.com"],
        "srv2.onion": ["example.org"]
    }


def test_load_yamls_empty_and_comments(tmp_path):
    empty_file = tmp_path / "empty.yml"
    empty_file.write_text("# Only comments here\n")
    mapping = config_handlers.load_yamls(str(empty_file))
    assert mapping == {}


def test_load_yamls_nonexistent_path():
    mapping = config_handlers.load_yamls("/non/existent/path/12345")
    assert mapping == {}


def test_bundled_reference_config_is_a_readable_file():
    bundled = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        os.pardir, "onionrouter", "configs", "onionrouter.ini")
    assert os.path.isfile(bundled)
    assert os.path.isfile(OnionRouter.ref_config)
