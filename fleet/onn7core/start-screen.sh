#!/bin/sh
# The stock console font comes from Arch's kbd package.
set -eu
gzip -dc /usr/share/kbd/consolefonts/lat9-16.psf.gz > /run/onn-console.psf
exec /usr/local/lib/onn-bootstrap/drm-screen --show /run/onn-console.psf
