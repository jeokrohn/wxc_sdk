"""Tests for the unit-test token cache backends."""

from pathlib import Path

import pytest

from tests.token_cache import UnitTestTokenCache


class MemoryKeyring:
    """Minimal in-memory keyring used to exercise migration behavior."""

    def __init__(self) -> None:
        """Initialize an empty fake keyring."""
        self.entries: dict[tuple[str, str], str] = {}
        self.fail_writes = False

    def get_password(self, service: str, username: str) -> str | None:
        """Return a stored password for the service and username."""
        return self.entries.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        """Store a password or simulate a Keychain write failure."""
        if self.fail_writes:
            raise RuntimeError('write denied')
        self.entries[(service, username)] = password


def test_file_backend_round_trips_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify non-macOS platforms retain YAML file storage.

    :param tmp_path: Temporary directory supplied by pytest.
    :param monkeypatch: Pytest fixture for replacing platform detection.
    """
    path = tmp_path / 'tokens.yml'
    monkeypatch.setattr('tests.token_cache.sys.platform', 'linux')
    data = {'access_token': 'access', 'refresh_token': 'refresh'}

    UnitTestTokenCache.write('test', path, data)

    assert UnitTestTokenCache.read('test', path) == data


def test_macos_imports_and_removes_yaml_after_keyring_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Migrate the legacy cache only after the Keychain write succeeds.

    :param tmp_path: Temporary directory supplied by pytest.
    :param monkeypatch: Pytest fixture for replacing platform and Keychain access.
    """
    path = tmp_path / 'tokens.yml'
    path.write_text('access_token: access\nrefresh_token: refresh\n')
    keyring = MemoryKeyring()
    monkeypatch.setattr('tests.token_cache.sys.platform', 'darwin')
    monkeypatch.setattr(UnitTestTokenCache, '_keyring', staticmethod(lambda: keyring))

    assert UnitTestTokenCache.read('test', path) == {
        'access_token': 'access',
        'refresh_token': 'refresh',
    }
    assert not path.exists()
    assert UnitTestTokenCache.read('test', path)['refresh_token'] == 'refresh'


def test_failed_macos_import_preserves_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the source file intact when Keychain migration fails.

    :param tmp_path: Temporary directory supplied by pytest.
    :param monkeypatch: Pytest fixture for replacing platform and Keychain access.
    """
    path = tmp_path / 'tokens.yml'
    path.write_text('access_token: access\n')
    keyring = MemoryKeyring()
    keyring.fail_writes = True
    monkeypatch.setattr('tests.token_cache.sys.platform', 'darwin')
    monkeypatch.setattr(UnitTestTokenCache, '_keyring', staticmethod(lambda: keyring))

    with pytest.raises(RuntimeError, match='Could not migrate'):
        UnitTestTokenCache.read('test', path)

    assert path.is_file()


def test_macos_read_failure_does_not_fall_back_to_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail visibly when Keychain access is denied instead of reading YAML.

    :param tmp_path: Temporary directory supplied by pytest.
    :param monkeypatch: Pytest fixture for replacing platform and Keychain access.
    """
    path = tmp_path / 'tokens.yml'
    path.write_text('access_token: access\n')
    monkeypatch.setattr('tests.token_cache.sys.platform', 'darwin')

    def fail_keyring():
        """Simulate a Keychain read error."""
        raise RuntimeError('Keychain unavailable')

    monkeypatch.setattr(UnitTestTokenCache, '_keyring', staticmethod(fail_keyring))

    with pytest.raises(RuntimeError, match='Keychain unavailable'):
        UnitTestTokenCache.read('test', path)


def test_explicit_migration_processes_all_present_known_caches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Migrate known files directly without invoking test setup.

    :param tmp_path: Temporary directory supplied by pytest.
    :param monkeypatch: Pytest fixture for replacing platform and Keychain access.
    """
    (tmp_path / 'testtoken.yml').write_text('access_token: admin-access\n')
    (tmp_path / 'scim_service_app.yml').write_text('access_token: scim-access\n')
    keyring = MemoryKeyring()
    monkeypatch.setattr('tests.token_cache.sys.platform', 'darwin')
    monkeypatch.setattr(UnitTestTokenCache, '_keyring', staticmethod(lambda: keyring))

    outcomes = UnitTestTokenCache.migrate_existing(tmp_path)

    assert outcomes == [('admin', 'migrated'), ('service-app.scim', 'migrated')]
    assert not (tmp_path / 'testtoken.yml').exists()
    assert not (tmp_path / 'scim_service_app.yml').exists()
