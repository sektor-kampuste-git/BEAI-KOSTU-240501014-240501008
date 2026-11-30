import importlib


def test_core_paketi_yuklenir():
    assert importlib.import_module("core") is not None
