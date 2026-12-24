import zipfile

import pytest

from sales_analytics import source


def archive(path, name, content):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(name, content)
    return path


def test_a_changed_download_is_refused(tmp_path):
    changed = archive(tmp_path / "retail.zip", source.WORKBOOK_NAME, b"edited")
    with pytest.raises(source.FingerprintError, match="SHA-256"):
        source.unpack(changed, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_only_the_expected_workbook_is_unpacked(tmp_path):
    odd = archive(tmp_path / "retail.zip", "../elsewhere.xlsx", b"x")
    with pytest.raises(source.FingerprintError, match="online_retail_II.xlsx"):
        source.unpack(odd, tmp_path / "out", expected_sha256=source.sha256(odd))
    assert not (tmp_path / "elsewhere.xlsx").exists()
