"""Secure storage for unit-test token caches."""

import sys
from pathlib import Path
from typing import Any

import yaml


class UnitTestTokenCache:
    """Read and write YAML-shaped token data using Keychain on macOS.

    On other platforms, this class preserves the existing YAML file cache behavior.
    """

    service_name = 'wxc_sdk.unit_tests.tokens'
    legacy_cache_files = (
        ('admin', 'testtoken.yml'),
        ('integration.test_integration', 'test_integration.yml'),
        ('users', 'user_tokens.yml'),
        ('service-app.scim', 'scim_service_app.yml'),
        ('service-app.recording_service_app', 'recording_service_app.yml'),
        ('service-app.guests', 'guest_service_token.yml'),
    )

    @classmethod
    def read(cls, cache_name: str, legacy_path: str | Path) -> Any:
        """Read a cache entry and migrate a legacy YAML file on macOS.

        :param cache_name: Stable account name for the logical token cache.
        :param legacy_path: Existing YAML file path used for one-time migration.
        :return: Parsed cache data, or ``None`` if no cache exists.
        :raises RuntimeError: If Keychain access or migration fails on macOS.
        """
        path = Path(legacy_path)
        if sys.platform != 'darwin':
            if not path.is_file():
                return None
            with path.open() as cache_file:
                return yaml.safe_load(cache_file)

        keyring = cls._keyring()
        try:
            serialized = keyring.get_password(cls.service_name, cache_name)
        except Exception as error:
            raise RuntimeError(f'Could not read unit-test token cache {cache_name!r} from macOS Keychain') from error
        if serialized is not None:
            try:
                return yaml.safe_load(serialized)
            except yaml.YAMLError as error:
                raise RuntimeError(f'Invalid token cache data in macOS Keychain entry {cache_name!r}') from error

        if not path.is_file():
            return None
        try:
            serialized = path.read_text()
            data = yaml.safe_load(serialized)
            keyring.set_password(cls.service_name, cache_name, serialized)
            path.unlink()
        except Exception as error:
            raise RuntimeError(f'Could not migrate unit-test token cache {path} to macOS Keychain') from error
        return data

    @classmethod
    def write(cls, cache_name: str, legacy_path: str | Path, data: Any) -> None:
        """Persist token cache data in Keychain on macOS or YAML elsewhere.

        :param cache_name: Stable account name for the logical token cache.
        :param legacy_path: YAML cache path used on non-macOS platforms.
        :param data: YAML-serializable cache data.
        :raises RuntimeError: If Keychain access fails on macOS.
        """
        serialized = yaml.safe_dump(data)
        if sys.platform != 'darwin':
            Path(legacy_path).write_text(serialized)
            return
        keyring = cls._keyring()
        try:
            keyring.set_password(cls.service_name, cache_name, serialized)
        except Exception as error:
            raise RuntimeError(f'Could not write unit-test token cache {cache_name!r} to macOS Keychain') from error

    @staticmethod
    def _keyring() -> Any:
        """Return the active macOS Keychain backend.

        :return: The configured Keychain backend.
        :raises RuntimeError: If ``keyring`` is unavailable or another backend is active.
        """
        try:
            import keyring
            from keyring.backends.macOS import Keyring

            backend = keyring.get_keyring()
        except Exception as error:
            raise RuntimeError(
                'macOS unit-test token caching requires the keyring package and Keychain backend'
            ) from error
        if not isinstance(backend, Keyring):
            raise RuntimeError(
                'macOS unit-test token caching requires the macOS Keychain backend; '
                f'found {type(backend).__module__}.{type(backend).__name__}'
            )
        return keyring

    @classmethod
    def migrate_existing(cls, tests_dir: str | Path) -> list[tuple[str, str]]:
        """Migrate known legacy token files without running unit tests.

        :param tests_dir: Directory containing the unit-test token files.
        :return: Pairs of cache names and outcomes (``migrated`` or ``already-present``).
        :raises RuntimeError: If called outside macOS or if migration fails.
        """
        if sys.platform != 'darwin':
            raise RuntimeError('The explicit unit-test token migration command requires macOS Keychain')

        outcomes = []
        for cache_name, file_name in cls.legacy_cache_files:
            legacy_path = Path(tests_dir) / file_name
            if not legacy_path.is_file():
                continue
            cls.read(cache_name, legacy_path)
            outcome = 'migrated' if not legacy_path.exists() else 'already-present'
            outcomes.append((cache_name, outcome))
        return outcomes
