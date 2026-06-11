#!/bin/bash
set -euo pipefail
systemctl start sage-api.service sage-worker.service
systemctl --no-pager --full status sage-api.service sage-worker.service
