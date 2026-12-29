#!/bin/bash -x

# Stop at the first failed step
set -e

# Install supervisord
sudo apt-get update
sudo apt-get install -y supervisor
# Create directory for supervisord conf.d
sudo mkdir -p /etc/supervisor/conf.d
# Create symbolic link to supervisord.conf in /etc/supervisor/conf.d
sudo rm -f /etc/supervisor/supervisord.conf
sudo ln -s /home/shaul/open-nano-dlp/supervisor/supervisord.conf /etc/supervisor/supervisord.conf

# Create supervisor user and group
sudo groupadd -f supervisor

# Add current user to supervisor group
sudo usermod -aG supervisor $USER


# Create the folder for the named pipes now and at every boot, and protect
# the layers in /tmp from the daily cleanup
sudo install -m 644 /home/shaul/open-nano-dlp/supervisor/tmpfiles.d/open-nano-sla.conf /etc/tmpfiles.d/open-nano-sla.conf
sudo systemd-tmpfiles --create /etc/tmpfiles.d/open-nano-sla.conf
