import sys

import pytest

from sinavkampi import __main__ as entry
from sinavkampi.__main__ import DataFolderInUse, hold_data_folder


def test_only_one_server_can_hold_a_data_folder(tmp_path):
    held = hold_data_folder(tmp_path / "data")
    with pytest.raises(DataFolderInUse):
        hold_data_folder(tmp_path / "data")
    hold_data_folder(tmp_path / "other").close()
    held.close()
    hold_data_folder(tmp_path / "data").close()


def test_a_second_server_stops_before_it_touches_the_data(tmp_path, monkeypatch):
    monkeypatch.setenv("SINAV_KAMPI_DATA", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["sinav-kampi", "--no-browser", "--port", "1"])
    monkeypatch.setattr(entry, "create_app", lambda settings: pytest.fail("data was opened"))
    held = hold_data_folder(tmp_path)
    with pytest.raises(SystemExit) as stop:
        entry.main()
    held.close()
    assert "zaten çalışıyor" in str(stop.value.code)
