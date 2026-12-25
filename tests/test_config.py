import pytest

from sinavkampi.config import load_settings


def test_defaults_stay_on_this_computer():
    settings = load_settings({})
    assert settings.ollama_url == "http://127.0.0.1:11434"
    assert settings.chat_model == "qwen3.5:4b"


def test_model_name_can_be_changed():
    assert load_settings({"SINAV_KAMPI_MODEL": "qwen3.5:9b"}).chat_model == "qwen3.5:9b"


def test_remote_model_server_is_refused():
    with pytest.raises(ValueError):
        load_settings({"SINAV_KAMPI_OLLAMA_URL": "http://example.com:11434"})
