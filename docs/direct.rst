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

Quantum register size
=====================

The number of qubits available on a given resource may vary. This is because the number of ions loaded in an AQT quantum computing resource is adjustable. All-to-all connectivity is always guaranteed, independently of the number of available qubits.

The number of qubits available for direct-access resources cannot be configured with this provider.


.. warning:: The number of qubits is fetched from the resource when initializing the resource handle, i.e. when calling :meth:`get_resource <qiskit_aqt_provider._direct.provider.DirectAccessProvider.get_resource>`. Subsequent transpilation calls will assume that at least this number of qubits is available.
