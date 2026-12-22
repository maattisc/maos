#!/bin/sh
# Removes everything direct-on.sh put in place: sudo sh direct-off.sh
nmcli connection delete maos-direct
systemctl disable --now maos-direct.service
rm -f /etc/systemd/system/maos-direct.service
systemctl daemon-reload
