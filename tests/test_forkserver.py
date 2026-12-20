# -*- coding: utf-8 -*-
"""Regression tests for Python 3.14 forkserver startup."""

import multiprocessing
import os
import socket

import pytest

from onionrouter.rerouter import OnionRouter, OnionRouterRunner


def test_bundled_reference_config_is_a_readable_file():
    bundled = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        os.pardir, "onionrouter", "configs", "onionrouter.ini")
    assert os.path.isfile(bundled)
    assert os.path.isfile(OnionRouter.ref_config)


def test_forkserver_worker_answers_query(dummy_onionrouter):
    if "forkserver" not in multiprocessing.get_all_start_methods():
        pytest.skip("forkserver start method is unavailable")

    resolver = OnionRouterRunner.craft_resolver(
        OnionRouterRunner.silent_callback)
    client, worker = socket.socketpair()
    process = multiprocessing.get_context("forkserver").Process(
        target=resolver, args=(dummy_onionrouter, worker))
    process.start()
    worker.close()
    try:
        client.sendall(b"get m@example.com\n")
        assert client.recv(1024) == b"200 :\n"
    finally:
        client.close()
        process.join(2)
        if process.is_alive():
            process.terminate()
            process.join(2)
