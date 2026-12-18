.. _direct:

==========
User guide
==========

This guide covers usage of the Qiskit AQT provider package with direct-access computing resources. Use this guide if you have an on-premise device. If you are using the AQT Arnica cloud portal, please refer to the :ref:`cloud` guide.

.. _direct-usage:

Usage
==============

The recommended way to use the :class:`AQTProvider <qiskit_aqt_provider.aqt_provider.AQTProvider>` class to access resources directly is as a context manager. This will ensure that connections are properly cleaned up when leaving the context.

.. code-block:: python

   from qiskit_aqt_provider import AQTProvider

   with AQTProvider() as provider:
      direct_access = provider.direct_access()
      backend = direct_access.get_resource("http://URL")
      ...


Contact your local system administrator to determine the exact base URL and which authentication is required, i.e. no authentication, basic authentication with username and password, or bearer authentication with an access token.

Pass
the token as the second argument to :meth:`get_resource <qiskit_aqt_provider._direct.provider.DirectAccessProvider.get_resource>`
when one is required; if omitted, no bearer authorization header is sent.

For HTTP basic authentication, pass the username and password as a tuple with ``basic_auth`` instead of an access token:

.. code-block:: python

   backend = direct_access.get_resource("https://URL", basic_auth=("USERNAME", "PASSWORD"))


When using TLS, certificate verification is enabled by default, but for a resource with a self-signed TLS certificate, disable certificate verification
when first requesting the direct access provider:

.. code-block:: python

   with AQTProvider() as provider:
      direct_access = provider.direct_access(verify_ssl=False)
      backend = direct_access.get_resource("https://URL", "MY_ACCESS_TOKEN")

Setting ``verify_ssl=False`` disables all TLS certificate verification, including hostname and expiry checks;
use it only for trusted resources.
The direct access provider is cached, so this setting applies to all resources
accessed through that instance and cannot be changed by later calls to
``direct_access()``. Calls without a flag reuse the cached setting; explicitly
requesting a different setting raises ``ValueError``. The ``verify_ssl`` property
is read-only. Create a new ``AQTProvider`` to use a different setting.

Gateset selection
=================

The resource selects its gateset from the operations reported by the API. Older systems
without the operations endpoint default to Ibex. To use Lynx as the fallback, pass
``default_gateset`` when acquiring the resource:

.. code-block:: python

   from qiskit_aqt_provider.gateset import GateSet

   backend = direct_access.get_resource("https://URL", default_gateset=GateSet.LYNX)

The default is used only when the operations endpoint returns HTTP 404. Operations
reported by the API always take precedence.

Quantum register size
=====================

The number of qubits available on a given resource may vary. This is because the number of ions loaded in an AQT quantum computing resource is adjustable. All-to-all connectivity is always guaranteed, independently of the number of available qubits.

The number of qubits available for direct-access resources cannot be configured with this provider.


.. warning:: The number of qubits is fetched from the resource when initializing the resource handle, i.e. when calling :meth:`get_resource <qiskit_aqt_provider._direct.provider.DirectAccessProvider.get_resource>`. Subsequent transpilation calls will assume that at least this number of qubits is available.
