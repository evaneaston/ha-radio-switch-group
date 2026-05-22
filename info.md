# Radio Switch Group

Make a labeled set of switches behave like radio buttons: at most one on at
a time, with optional "always keep one on" enforcement.

Membership is driven entirely by a Home Assistant label — add the label to
a switch or input_boolean and it joins the group; remove it and it leaves.
Each configured group is a device with a `select` entity (the currently
active member) and a `button` entity for manual reconciliation.

See the README for installation and configuration.
