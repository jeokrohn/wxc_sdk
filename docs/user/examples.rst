Examples
========

Code examples can be found in the `examples directory on GitHub`_

Also take a look at the unit tests in the `tests directory`_.

Get all calling users
---------------------

Source: |calling_users.py|_

.. |calling_users.py| replace:: ``calling_users.py``


.. literalinclude:: ../../examples/calling_users.py
    :linenos:


Get all calling users (async variant)
-------------------------------------

Source: |calling_users_async.py|_

.. |calling_users_async.py| replace:: ``calling_users_async.py``


.. literalinclude:: ../../examples/calling_users_async.py
    :linenos:


Get all users without phones
----------------------------

Source: |users_wo_devices.py|_

.. |users_wo_devices.py| replace:: ``users_wo_devices.py``


.. literalinclude:: ../../examples/users_wo_devices.py
    :linenos:

Default call forwarding settings for all users
----------------------------------------------

This example start with the list of all calling users and then calls
:meth:`wxc_sdk.person_settings.forwarding.PersonForwardingApi.configure` for each user. To speed up things a
``ThreadPoolExecutor`` is used and all update operations are scheduled for execution by the thread pool.

Source: |reset_call_forwarding.py|_

.. |reset_call_forwarding.py| replace:: ``reset_call_forwarding.py``

.. literalinclude:: ../../examples/reset_call_forwarding.py
    :linenos:

Modify number of rings configuration for users read from CSV
------------------------------------------------------------

Here we read a bunch of user email addresses from a CSV. The CSV as an ERROR column and we only want to consider
users without errors.

For all these users a VM setting is updated and the results are written to a CSV for further processing.

Source: |modify_voicemail.py|_

.. |modify_voicemail.py| replace:: ``modify_voicemail.py``

.. literalinclude:: ../../examples/modify_voicemail.py
    :linenos:

Holiday schedule w/ US national holidays for all US locations
-------------------------------------------------------------

This example uses the Calendarific API at https://calendarific.com/ to get a list of national US holidays and creates
a "``National Holidays``" holiday schedule for all US locations with all these national holidays.

A rudimentary API implementation in |calendarific.py|_ is used for the requests to https://calendarific.com/.
Calendarific APIs require all requests to be authenticated using an API key. You can `sign up for a free account`_ to get
a free API account key which then is read from environment variable ``CALENDARIFIC_KEY``.

.. |calendarific.py| replace:: ``calendarific.py``

Source: |us_holidays.py|_

.. |us_holidays.py| replace:: ``us_holidays.py``

.. literalinclude:: ../../examples/us_holidays.py
    :linenos:


Holiday schedule w/ US national holidays for all US locations (async variant)
-----------------------------------------------------------------------------

This example uses the Calendarific API at https://calendarific.com/ to get a list of national US holidays and creates
a "``National Holidays``" holiday schedule for all US locations with all these national holidays.

A rudimentary API implementation in |calendarific.py|_ is used for the requests to https://calendarific.com/.
Calendarific APIs require all requests to be authenticated using an API key. You can `sign up for a free account`_ to get
a free API account key which then is read from environment variable ``CALENDARIFIC_KEY``.

Source: |us_holidays_async.py|_

.. |us_holidays_async.py| replace:: ``us_holidays_async.py``

.. literalinclude:: ../../examples/us_holidays_async.py
    :linenos:


Persist tokens and obtain new tokens interactively
--------------------------------------------------

A typical problem specifically when creating CLI scripts is how to obtain valid access tokens for the API operations.
If your code wants to invoke Webex REST APIs on behalf of a user then an integration is needed. The concepts of
integrations are explained at the `"Integrations" page on developer.cisco.com`_.

This example code shows how an OAUth Grant flow for an integration can be initiated from a script by using the Python
`webbrowser module`_ and calling the ``open()`` method with the authorization URL of a given integration to open that
URL in the system web browser. The user can then authenticate and grant access to the integration. In the last
step of a successful authorization flow the web browser is redirected to the ``redirect_url`` of the
integration.

The example code starts a primitive web server serving GET requests to ``http://localhost:6001/redirect``.
This URL has to be the redirect URL of the integration you create under `My Webex Apps on developer.webex.com`_.

The sample script reads the integration parameters from environment variables (``TOKEN_INTEGRATION_CLIENT_ID``,
``TOKEN_INTEGRATION_CLIENT_SECRET``, ``TOKEN_INTEGRATION_CLIENT_SCOPES``). These variables can also be defined in
``get_tokens.env`` in the current directory:

.. literalinclude:: ../../examples/get_tokens.env (sample)

The sample code persists the tokens in ``get_tokens.yml`` in the current directory. On startup the sample code tries
to read tokens from that file. If needed a new access token is obtained using the refresh token.

An OAuth flow is only initiated if no (valid) tokens could be read from ``get_tokens.yml``

Source: |get_tokens.py|_

.. |get_tokens.py| replace:: ``get_tokens.py``

.. literalinclude:: ../../examples/get_tokens.py
    :linenos:


Read/update call intercept settings of a user
---------------------------------------------

.. code-block:: text

     Usage: call_intercept.py [OPTIONS] USER_EMAIL [ON_OFF]:[on|off]

     read/update call intercept settings of a calling user.

    ╭─ Arguments ────────────────────────────────────────────────────────────────────────────────╮
    │ *    user_email      EMAIL_TYPE         email address of user [required]                   │
    │      on_off          [ON_OFF]:[on|off]  operation to apply.                                │
    ╰────────────────────────────────────────────────────────────────────────────────────────────╯
    ╭─ Options ──────────────────────────────────────────────────────────────────────────────────╮
    │ --token                     TEXT  Access token can be provided using --token argument, set │
    │                                   in WEBEX_ACCESS_TOKEN environment variable or can be a   │
    │                                   service app token. For the latter set environment        │
    │                                   variables ('SERVICE_APP_REFRESH_TOKEN',                  │
    │                                   'SERVICE_APP_CLIENT_ID', 'SERVICE_APP_CLIENT_SECRET').   │
    │                                   Environment variables can also be set in service_app.env │
    │ --install-completion              Install completion for the current shell.                │
    │ --show-completion                 Show completion for the current shell, to copy it or     │
    │                                   customize the installation.                              │
    │ --help                            Show this message and exit.                              │
    ╰────────────────────────────────────────────────────────────────────────────────────────────╯

     Example: ./call_intercept.py bob@example.com on



Source: |call_intercept.py|_

.. |call_intercept.py| replace:: ``call_intercept.py``

.. literalinclude:: ../../examples/call_intercept.py
    :linenos:

Read/update call queue agent join states
----------------------------------------

.. code-block:: text

    usage: queue_helper.py [-h] [--location LOCATION [LOCATION ...]]
                           [--queue QUEUE [QUEUE ...]]
                           [--join JOIN_AGENT [JOIN_AGENT ...]]
                           [--unjoin UNJOIN_AGENT [UNJOIN_AGENT ...]]
                           [--remove REMOVE_USER [REMOVE_USER ...]]
                           [--add ADD_USER [ADD_USER ...]] [--dryrun]
                           [--token TOKEN]
    
    Modify call queue settings from the CLI
    
    optional arguments:
      -h, --help            show this help message and exit
      --location LOCATION [LOCATION ...], -l LOCATION [LOCATION ...]
                            name of location to work on. If missing then work on
                            all locations.
      --queue QUEUE [QUEUE ...], -q QUEUE [QUEUE ...]
                            name(s) of queue(s) to operate on. If missing then
                            work on all queues in location.
      --join JOIN_AGENT [JOIN_AGENT ...], -j JOIN_AGENT [JOIN_AGENT ...]
                            Join given user(s) on given queue(s). Can be "all" to
                            act on all agents.
      --unjoin UNJOIN_AGENT [UNJOIN_AGENT ...], -u UNJOIN_AGENT [UNJOIN_AGENT ...]
                            Unjoin given agent(s) from given queue(s). Can be
                            "all" to act on all agents.
      --remove REMOVE_USER [REMOVE_USER ...], -r REMOVE_USER [REMOVE_USER ...]
                            Remove given agent from given queue(s). Can be "all"
                            to act on all agents.
      --add ADD_USER [ADD_USER ...], -a ADD_USER [ADD_USER ...]
                            Add given users to given queue(s).
      --dryrun, -d          Dry run; don't apply any changes
      --token TOKEN         admin access token to use

The script uses the access token passed via the CLI, reads one from the WEBEX_ACCESS_TOKEN environment variable or
obtains tokens via an OAuth flow. For the last option the integration parameters are read from environment variables
which can be set in a ``queue_helper.env`` file in the current directory.

Source: |queue_helper.py|_

.. |queue_helper.py| replace:: ``queue_helper.py``

.. literalinclude:: ../../examples/queue_helper.py
    :linenos:

Using service APP tokens to access a API endpoints
--------------------------------------------------

The script uses service app credentials to get an access token and then use this access token to call Webex Calling
APIs.

Source: |service_app.py|_

.. |service_app.py| replace:: ``service_app.py``

.. literalinclude:: ../../examples/service_app.py
    :linenos:

Pool unassigned TNs on hunt groups to catch calls to unassigned TNs
-------------------------------------------------------------------

This script looks for unassigned TNs and assigns them to HGs that are forwarded to the locations main number.
The idea is to catch all incoming calls to unassigned TNs and handle them accordingly.

.. code-block:: text

    usage: catch_tns.py [-h] [--test] [--location LOCATION] [--token TOKEN]
                        [--cleanup]
    
    optional arguments:
      -h, --help           show this help message and exit
      --test               test only; don't actually apply any config
      --location LOCATION  Location to work on
      --token TOKEN        admin access token to use.
      --cleanup            remove all pooling HGs
   


Source: |catch_tns.py|_

.. |catch_tns.py| replace:: ``catch_tns.py``

.. literalinclude:: ../../examples/catch_tns.py
    :linenos:

Downgrade room device workspaces from Webex Calling to free calling
-------------------------------------------------------------------

This script looks for workspaces in a given location (or all workspaces) and downgrades them from Webex Calling to free
calling.

.. code-block:: text

    usage: room_devices.py [-h] [--location LOCATION] [--wsnames WSNAMES] [--test] {show,clear}

    CLI tool to manage room device calling entitlements

    positional arguments:
      {show,clear}         show: show all room devices with their calling settings, clear:
                           remove calling license from devices

    options:
      -h, --help           show this help message and exit
      --location LOCATION  work on devices in given location
      --wsnames WSNAMES    file name of a file with workspace names to operate on; one name per
                           line
      --test               test run only
    (wxc-sdk-py3.11) ➜  examples git:(master) ✗ ./room_devices.py --help
    usage: room_devices.py [-h] [--location LOCATION] [--wsnames WSNAMES] [--test] {show,clear}

    CLI tool to manage room device calling entitlements

    positional arguments:
      {show,clear}         show: show all room devices with their calling settings, clear: remove
                           calling license from devices

    options:
      -h, --help           show this help message and exit
      --location LOCATION  work on devices in given location
      --wsnames WSNAMES    file name of a file with workspace names to operate on; one name per
                           line
      --test               test run only

Source: |room_devices.py|_

.. |room_devices.py| replace:: ``room_devices.py``

.. literalinclude:: ../../examples/room_devices.py
    :linenos:


Logout users by selectively revoking authorizations
---------------------------------------------------

Selectively revoke authorizations.

.. code-block:: text

    usage: logout_users.py [-h] [--appname APPNAME] [--test] email

    CLI tool to logout users by revoking user authorizations

    positional arguments:
      email              single email or path to file w/ email addresses (one email address per
                         line). "all" can be used to print authorizations for all users. "all"
                         cannot be combined with other parameters and no authorizations will be
                         revoked in this case."

    options:
      -h, --help         show this help message and exit
      --appname APPNAME  regular expression matching authorization application names. When missing
                         authorizations for all client ids defined in the script are revoked
      --test             test run only

Source: |logout_users.py|_

.. |logout_users.py| replace:: ``logout_users.py``

.. literalinclude:: ../../examples/logout_users.py
    :linenos:

Leave spaces with no activity in the last n days
-------------------------------------------------

Leave spaces w/o recent activity.

.. code-block:: text

    usage: leave_spaces.py [-h] [--days DAYS] [--token TOKEN] [--no_test] [--no_messages]
                           [--keep KEEP]

    leave spaces with no activity

    options:
      -h, --help            show this help message and exit
      --days DAYS, -d DAYS  days since last activity; default: 1095
      --token TOKEN         Personal access token to use. If not provided script will try to read
                            token from WEBEX_ACCESS_TOKEN environment variable.
      --no_test             Don't test; actually leave the spaces
      --no_messages         Only leave spaces that have no messages
      --keep KEEP, -k KEEP  file with list of spaces to keep

Source: |leave_spaces.py|_

.. |leave_spaces.py| replace:: ``leave_spaces.py``

.. literalinclude:: ../../examples/leave_spaces.py
    :linenos:


Provision location level access codes from a CSV file
-----------------------------------------------------

Provision location level access codes from a CSV file

.. code-block:: text

     Usage: access_codes.py [OPTIONS] CSV_FILE

     Provision location level access codes from a CSV file

    ╭─ Arguments ────────────────────────────────────────────────────────────────────────────────╮
    │ *    csv_file      PATH  CSV file with access codes [required]                             │
    ╰────────────────────────────────────────────────────────────────────────────────────────────╯
    ╭─ Options ──────────────────────────────────────────────────────────────────────────────────╮
    │ --dry-run                         Do not make any changes                                  │
    │ --token                     TEXT  Access token can be provided using --token argument, set │
    │                                   in WEBEX_ACCESS_TOKEN environment variable or can be a   │
    │                                   service app token. For the latter set environment        │
    │                                   variables ('SERVICE_APP_REFRESH_TOKEN',                  │
    │                                   'SERVICE_APP_CLIENT_ID', 'SERVICE_APP_CLIENT_SECRET').   │
    │                                   Environment variables can also be set in                 │
    │                                   service_app.env                                          │
    │ --install-completion              Install completion for the current shell.                │
    │ --show-completion                 Show completion for the current shell, to copy it or     │
    │                                   customize the installation.                              │
    │ --help                            Show this message and exit.                              │
    ╰────────────────────────────────────────────────────────────────────────────────────────────╯

Source: |access_codes.py|_

.. |access_codes.py| replace:: ``access_codes.py``

.. literalinclude:: ../../examples/access_codes.py
    :linenos:


Bulk assign/unassign agents to/from call queues
-----------------------------------------------

Bulk assign/unassign agents to/from call queues

.. code-block:: text

    usage: queue_agents.py [-h] (--add | --remove) --queues QUEUES --agent AGENT [--token TOKEN]
                           [--debug] [--har] [--dry-run]

    Bulk manage agents in call queues

    options:
      -h, --help       show this help message and exit
      --add            Add agent(s) to specified queues
      --remove         Remove agent(s) from specified queues
      --queues QUEUES  Text file with list of call queue names (one per line). Each line should
                       be the a location name and a queue name separated by a colon. Example:
                       "Location1:Queue1"
      --agent AGENT    Single agent email address or text file with agent email addresses (one
                       per line)
      --token TOKEN    admin access token to use. If no token is given then the script will try
                       to use service app tokens. The service app parameters are read from
                       environment variables SERVICE_APP_ID, SERvICE_APP_SECRET, and
                       SERVICE_APP_REFRESH. These parameters can also be defined in
                       "queue_agents.env" file. Service app tokens are cached in
                       "queue_agents.yml". If no access token is passed and no service app is
                       defined then the script falls back to try to read an access token from
                       environment variable WEBEX_ACCESS_TOKEN.
      --debug          Enable debug output
      --har            Enable HAR output
      --dry-run        Simulate the operation without making actual changes

    Example: queue_agents.py --queues queues.txt --agent agents.txt --add

Source: |queue_agents.py|_

.. |queue_agents.py| replace:: ``queue_agents.py``

.. literalinclude:: ../../examples/queue_agents.py
    :linenos:

Bulk add phone numbers to locations
-----------------------------------

Bulk add TNs to Webex Calling locations

.. code-block:: text

     Usage: add_numbers.py [OPTIONS] FILE

     Add TNs to Webex Calling locations

    ╭─ Arguments ────────────────────────────────────────────────────────────────────────────────╮
    │ *    file      PATH  CSV file with location names and TNs [required]                       │
    ╰────────────────────────────────────────────────────────────────────────────────────────────╯
    ╭─ Options ──────────────────────────────────────────────────────────────────────────────────╮
    │ --dry-run                         Do not make any changes                                  │
    │ --verbose                         Print debug information                                  │
    │ --log-file                  PATH  Log file. If extension is .har, log in HAR format        │
    │ --token                     TEXT  Access token can be provided using --token argument, set │
    │                                   in WEBEX_ACCESS_TOKEN environment variable or can be a   │
    │                                   service app token. For the latter set environment        │
    │                                   variables ('SERVICE_APP_REFRESH_TOKEN',                  │
    │                                   'SERVICE_APP_CLIENT_ID', 'SERVICE_APP_CLIENT_SECRET').   │
    │                                   Environment variables can also be set in add_numbers.env │
    │ --inactive                        Add TNs as inactive                                      │
    │ --install-completion              Install completion for the current shell.                │
    │ --show-completion                 Show completion for the current shell, to copy it or     │
    │                                   customize the installation.                              │
    │ --help                            Show this message and exit.                              │
    ╰────────────────────────────────────────────────────────────────────────────────────────────╯

     Example: ./add_numbers.py add_numbers.csv --log-file add_numbers.har --dry-run

Source: |add_numbers.py|_

.. |add_numbers.py| replace:: ``add_numbers.py``

.. literalinclude:: ../../examples/add_numbers.py
    :linenos:

Bulk add outgoing call permission patterns to locations
-------------------------------------------------------

Bulk add outgoing call permission patterns to locations

.. code-block:: text

    usage: ocp_pattern.py [-h] [--token TOKEN] [--dry-run] [--verbose] [--log-file LOG_FILE]
                          location patterns

    Provision OCP patterns for one or all locations

    positional arguments:
      location             Location to provision OCP patterns for. Use "all" to provision for
                           all locations
      patterns             File with patterns to provision. File has one pattern per line. Use
                           "remove" to remove all patterns previously provisioned by the
                           script

    optional arguments:
      -h, --help           show this help message and exit
      --token TOKEN        Access token can be provided using --token argument, set in
                           WEBEX_ACCESS_TOKEN environment variable or can be a service app
                           token. For the latter set environment variables
                           ('SERVICE_APP_REFRESH_TOKEN', 'SERVICE_APP_CLIENT_ID',
                           'SERVICE_APP_CLIENT_SECRET'). Environment variables can also be set
                           in ocp_pattern.env
      --dry-run            Dry run, do not provision anything
      --verbose            Print debug information
      --log-file LOG_FILE  Log file. If extension is .har, log in HAR format

    Example: ocp_pattern.py all ocp_pattern.txt --log-file ocp_pattern.har --dry-run

Source: |ocp_pattern.py|_

.. |ocp_pattern.py| replace:: ``ocp_pattern.py``

.. literalinclude:: ../../examples/ocp_pattern.py
    :linenos:


Bulk provisioning of 3rd party devices in Workspaces
----------------------------------------------------

Bulk provisioning of 3rd party devices in Workspaces

.. code-block:: text

    usage: workspace_w_3rd_party.py [-h] [--token TOKEN] [--dry-run]
                                    [--log-file LOG_FILE] [--cleanup]
                                    csv [output]

    Provision workspaces with 3rd party devices.

    positional arguments:
      csv                  CSV with workspaces to provision. CSV has the
                           following columns: * workspace name: the workspace
                           will be created * location name: must be an
                           existing location * extension (optional); if
                           missing a new extension will be generated starting
                           at 2000 * MAC address; if empty a new (dummy) MAC
                           address will be generated as DEAD-DEAD-XXXX *
                           password (optional); if missing a new (random
                           password will be generated
      output               Output CSV with the provisioning results. Not
                           required in dry-run mode

    optional arguments:
      -h, --help           show this help message and exit
      --token TOKEN        Access token can be provided using --token
                           argument, set in WEBEX_ACCESS_TOKEN environment
                           variable or can be a service app token. For the
                           latter set environment variables
                           ('SERVICE_APP_REFRESH_TOKEN',
                           'SERVICE_APP_CLIENT_ID',
                           'SERVICE_APP_CLIENT_SECRET'). Environment variables
                           can also be set in workspace_w_3rd_party.env
      --dry-run            Dry run, do not provision anything
      --log-file LOG_FILE  Log file. If extension is .har, log in HAR format
      --cleanup            remove workspaces

    Example: workspace_w_3rd_party.py input.csv output.csv --log-file log.har

Source: |workspace_w_3rd_party.py|_

.. |workspace_w_3rd_party.py| replace:: ``workspace_w_3rd_party.py``

.. literalinclude:: ../../examples/workspace_w_3rd_party.py
    :linenos:

Provision Poly devices from a CSV
---------------------------------

This example validates supported third-party device models, MAC addresses, and user or workspace display names before
creating devices. It writes one result row for each input row with a ``result`` column indicating success or the row
error. Use ``--dry-run`` to check the CSV without creating devices. Add
``--log-file requests.log`` to capture SDK debug logs, or use a ``.har`` extension (for example,
``--log-file requests.har``) for HAR output. The SDK masks bearer authorization headers in HAR output, but the logs can
include secrets in request or response bodies. Log files are written with owner-only permissions; protect them
accordingly.

The input CSV requires ``model``, ``mac_address``, and ``display_name`` columns. Colon-separated MAC addresses are
accepted and stripped of colons for validation and creation. A sample input is provided here:

.. literalinclude:: ../../examples/bulk_poly_devices.csv (sample)
    :language: csv

The script accepts an explicit ``--token``, ``WEBEX_ACCESS_TOKEN``, or service app credentials in
``bulk_poly_devices.env``. The output report and cached service app tokens are written with owner-only permissions.
Copy and fill in this environment file to use a service app:

.. literalinclude:: ../../examples/bulk_poly_devices.env (sample)
    :language: text

Source: |bulk_poly_devices.py|_

.. |bulk_poly_devices.py| replace:: ``bulk_poly_devices.py``

.. literalinclude:: ../../examples/bulk_poly_devices.py
    :linenos:



.. _examples directory on GitHub: https://github.com/jeokrohn/wxc_sdk/tree/master/examples
.. _"Integrations" page on developer.cisco.com: https://developer.webex.com/docs/integrations

.. _get_tokens.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/get_tokens.py
.. _calling_users.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/calling_users.py
.. _calling_users_async.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/calling_users_async.py
.. _users_wo_devices.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/users_wo_devices.py
.. _us_holidays.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/us_holidays.py
.. _us_holidays_async.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/us_holidays_async.py
.. _calendarific.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/calendarific.py
.. _reset_call_forwarding.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/reset_call_forwarding.py
.. _modify_voicemail.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/modify_voicemail.py
.. _call_intercept.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/call_intercept.py
.. _queue_helper.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/queue_helper.py
.. _service_app.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/service_app.py
.. _catch_tns.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/catch_tns.py
.. _room_devices.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/room_devices.py
.. _logout_users.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/logout_users.py
.. _leave_spaces.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/leave_spaces.py
.. _access_codes.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/access_codes.py
.. _queue_agents.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/queue_agents.py
.. _add_numbers.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/add_numbers.py
.. _ocp_pattern.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/ocp_pattern.py
.. _workspace_w_3rd_party.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/workspace_w_3rd_party.py
.. _bulk_poly_devices.py: https://github.com/jeokrohn/wxc_sdk/blob/master/examples/bulk_poly_devices.py

.. _webbrowser module: https://docs.python.org/3/library/webbrowser.html
.. _My Webex Apps on developer.webex.com: https://developer.webex.com/my-apps

.. _tests directory: https://github.com/jeokrohn/wxc_sdk/tree/master/tests

.. _sign up for a free account: https://calendarific.com/signup



