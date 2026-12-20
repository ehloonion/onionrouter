#!/usr/bin/env python

"""
test_onionrouter
----------------------------------

Tests for `onionrouter` module.
"""

import pytest

from onionrouter.routers import OnionPostfixRerouter


class TestOnionRouter:
    def test_multiple_hostnames_support(self, dummy_onionrouter):
        assert len(dummy_onionrouter.myname) > 1

    def test_hostname_is_upper(self, dummy_onionrouter):
        assert all(x.isupper() for x in dummy_onionrouter.myname)

    def test_get_domain_multiple_at(self, dummy_onionrouter):
        with pytest.raises(RuntimeError):
            dummy_onionrouter.get_domain("user@example.com@example.net")

    def test_get_domain_no_email(self, dummy_onionrouter):
        with pytest.raises(RuntimeError):
            dummy_onionrouter.get_domain("lalla")

    def test_get_domain_correct_email(self, dummy_onionrouter):
        assert dummy_onionrouter.get_domain("user@example.com") == "example.com"

    def test_reroute_local_domain(self, dummy_onionrouter):
        assert dummy_onionrouter.reroute("example.com") == ("200 :",)

    def test_reroute_no_lazy_config(self, dummy_onionrouter,
                                    monkeypatch):
        dummy_answer = ("test",)
        monkeypatch.setattr(OnionPostfixRerouter, "reroute",
                            lambda *args: dummy_answer)
        assert dummy_onionrouter.reroute("testme") == dummy_answer

    def test_reroute_run_wrong_domain(self, dummy_onionrouter):
        assert (dummy_onionrouter.run("llalalla")
                == "500 Request key is not an email address")

    def test_reroute_multiple_findings(self, dummy_onionrouter,
                                       monkeypatch):
        dummy_answer = ("test1", "test2", "test3")
        monkeypatch.setattr(OnionPostfixRerouter, "reroute",
                            lambda *args: dummy_answer)
        assert dummy_onionrouter.run("t@t.c") == dummy_answer[0]

    def test_ignored_domains_exist(self, dummy_onionrouter):
        assert dummy_onionrouter.ignored_domains

    def test_ignored_domains_case_insensitive(self, dummy_onionrouter):
        assert all(x.isupper() for x in dummy_onionrouter.ignored_domains)

    def test_ignored_domain_rerouting(self, dummy_onionrouter):
        assert (dummy_onionrouter.run("please@iGnOrEd.ExAmPlE.cOm")
                == "500 Domain is in ignore list")

    def test_check_local_domain_before_ignored(self, dummy_onionrouter):
        assert dummy_onionrouter.run("m@example.com") == "200 :"
