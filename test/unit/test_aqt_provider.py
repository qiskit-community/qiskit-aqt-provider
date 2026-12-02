# This code is part of Qiskit.
#
# (C) Copyright Alpine Quantum Technologies GmbH 2023
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at [http://www.apache.org/licenses/LICENSE-2.0](http://www.apache.org/licenses/LICENSE-2.0).
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

from unittest import mock

import pytest

from qiskit_aqt_provider.aqt_provider import AQTProvider


def test_cloud_is_not_instantiate_on_provider_init() -> None:
    """The AQT provider should not instantiate its cloud provider on initialization."""
    p = AQTProvider()

    assert p._cloud is None


def test_cloud_is_cached() -> None:
    """The AQT provider should cache the cloud provider instance it creates."""
    p = AQTProvider()
    first = p.cloud()
    second = p.cloud()

    assert first is second


def test_exit_closes_cloud_provider_and_clears_cached_instance() -> None:
    """Exiting the provider context should close and clear the cached cloud provider."""
    provider = AQTProvider()
    cloud_provider = mock.Mock()
    provider._cloud = cloud_provider

    provider.__exit__(None, None, None)

    cloud_provider.close.assert_called_once_with()
    assert provider._cloud is None


def test_exit_without_cloud_is_noop() -> None:
    """Exiting context without an instantiated cloud provider should be a no-op."""
    provider = AQTProvider()

    provider.__exit__(None, None, None)

    assert provider._cloud is None


def test_direct_access_enables_certificate_verification_by_default() -> None:
    """The AQT provider should create a direct access provider with TLS verification enabled."""
    provider = AQTProvider()

    direct_access = provider.direct_access()

    assert direct_access.verify_ssl is True


def test_direct_access_allows_disabling_certificate_verification() -> None:
    """The AQT provider should forward an explicit TLS verification opt-out."""
    provider = AQTProvider()

    direct_access = provider.direct_access(verify_ssl=False)

    assert direct_access.verify_ssl is False


def test_direct_access_reuses_cached_setting_when_flag_is_omitted() -> None:
    """Calls without a TLS flag should preserve the cached provider's explicit opt-out."""
    provider = AQTProvider()
    first = provider.direct_access(verify_ssl=False)

    second = provider.direct_access()

    assert second is first
    assert second.verify_ssl is False


def test_direct_access_reuses_cached_provider_when_setting_matches() -> None:
    """An explicit matching TLS setting should return the existing provider."""
    provider = AQTProvider()
    first = provider.direct_access(verify_ssl=False)

    second = provider.direct_access(verify_ssl=False)

    assert second is first


def test_direct_access_rejects_disabling_verification_on_cached_provider() -> None:
    """An explicit opt-out should fail when the cached provider verifies certificates."""
    provider = AQTProvider()
    provider.direct_access()

    with pytest.raises(ValueError, match="Cannot change verify_ssl"):
        provider.direct_access(verify_ssl=False)


def test_direct_access_rejects_enabling_verification_on_cached_provider() -> None:
    """An explicit opt-in should fail when the cached provider skips certificate checks."""
    provider = AQTProvider()
    provider.direct_access(verify_ssl=False)

    with pytest.raises(ValueError, match="Cannot change verify_ssl"):
        provider.direct_access(verify_ssl=True)
