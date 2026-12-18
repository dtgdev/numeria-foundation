#!/bin/sh
# Enable this repository's Git hooks (.githooks/) for THIS clone only.
# Changes only this clone's .git/config, never your global Git settings.
set -e
cd "$(git rev-parse --show-toplevel)"
git config --local core.hooksPath .githooks
echo "Git hooks enabled for this clone (core.hooksPath=.githooks)."
