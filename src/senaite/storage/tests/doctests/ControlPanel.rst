Control Panel
-------------

The storage settings are listed with the other control panels. CMFCore
rewrites the icon expression of a control panel that has no expression type,
such as `string:`, when it lists the control panels. That is a write while a
page renders, which the CSRF protection refuses. So the icon expression of the
storage control panel has one.

Running this test from the buildout directory:

    bin/test -t ControlPanel

Test Setup
..........

Needed Imports:

    >>> from bika.lims import api
    >>> from Products.CMFCore.Expression import Expression
    >>> from senaite.storage.upgrade.v02_07_000 import import_controlpanel

Functional Helpers:

    >>> def get_configlet():
    ...     controlpanel = api.get_tool("portal_controlpanel")
    ...     configlets = controlpanel.listActions()
    ...     return [c for c in configlets if c.getId() == "senaite.storage"][0]

    >>> def get_icon_expr():
    ...     return get_configlet().icon_expr.text

Variables:

    >>> setup = api.get_tool("portal_setup")
    >>> icon_expr = "string:${portal_url}/senaite_theme/icon/storage"


The icon of the control panel
.............................

The icon expression of the storage control panel has an expression type:

    >>> get_icon_expr() == icon_expr
    True

A site installed before had an icon expression without one:

    >>> get_configlet().icon_expr = Expression("senaite_theme/icon/storage")
    >>> get_icon_expr()
    'senaite_theme/icon/storage'

The upgrade step imports the control panel again, with the expression type:

    >>> import_controlpanel(setup)
    >>> get_icon_expr() == icon_expr
    True
