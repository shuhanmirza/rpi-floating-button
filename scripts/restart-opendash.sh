#!/bin/bash
set -eu
/bin/bash "$(dirname "${BASH_SOURCE[0]}")/close-opendash.sh"
cd "$HOME/dash"
exec "$HOME/dash/bin/dash"
