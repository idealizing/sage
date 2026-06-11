# systemd Operations

Install the units from `deploy/systemd`, configure `/etc/sage/sage.env`, and start `sage-api.service` plus `sage-worker.service`. The units use `/data/sage`, run as `ubuntu`, write runtime state beneath `/var/lib/sage`, and log through journald. External MCP services are configured independently.
