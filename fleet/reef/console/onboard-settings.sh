#!/bin/sh
# Apply once as the console user in a D-Bus session. Onboard owns the layout.
set -eu
gsettings set org.onboard layout Compact
gsettings set org.onboard theme Nightshade
gsettings set org.onboard start-minimized false
gsettings set org.onboard show-status-icon false
gsettings set org.onboard.auto-show enabled false
gsettings set org.onboard.keyboard key-synth XTest
gsettings set org.onboard.icon-palette in-use false
gsettings set org.onboard.window docking-enabled true
gsettings set org.onboard.window docking-edge bottom
gsettings set org.onboard.window docking-shrink-workarea true
gsettings set org.onboard.window force-to-top false
gsettings set org.onboard.window window-handles ''
gsettings set org.onboard.window.portrait dock-height 480
gsettings set org.onboard.window.portrait dock-expand true
gsettings set org.onboard.window.landscape dock-height 320
gsettings set org.onboard.window.landscape dock-expand true
