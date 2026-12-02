"""
Shared test fixtures.

The configuration file is isolated for every test so that a developer's
personal `config.local.json` can never influence the result.
"""

import pytest

import aegisstack.agent.config as config_module


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch):
    """Prevent tests from reading a personal or ambient configuration file."""
    monkeypatch.setattr(config_module, "CONFIG_FILE_CANDIDATES", ())
    monkeypatch.setenv("AEGIS_CONFIG_FILE", str(config_module.PROJECT_ROOT / ".no-such-config.json"))
    config_module.reload_config()
    yield
    config_module.reload_config()
