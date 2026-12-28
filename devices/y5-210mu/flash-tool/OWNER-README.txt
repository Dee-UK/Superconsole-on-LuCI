SuperConsole for GreenPacket Y5-210MU  |  0.1.0  |  Private test build
=======================================================================

Start with --check. This installer has passed offline tests only. No physical
Y5 has been installed with this build. Use a spare unit with a known working
recovery method. Keep power connected and use wired Ethernet. The connection
will go down on restart. Do not run a vendor update at the same time.

Requirements

  * Existing SSH access as root. This program does not enable SSH.
  * Stock OpenWrt 23.05.3, Linux 5.15.150, matching GreenPacket bootloader,
    stock images and eMMC layout. Other variants stop at the checks.
  * Stock LuCI, its Lua dependencies, opkg, about 11 MiB free on /overlay
    and 32 MiB free in /tmp. Keep your stock login and SSH key handy.

Unzip the archive. Open a terminal in the extracted folder. These programs
have no Microsoft or Apple publisher signature. Verify the ZIP against the
SHA256SUMS supplied with the build before using it.

Check without installing

  Windows PowerShell     .\y5-installer.exe --check
  macOS or Linux         ./y5-installer --check

Enter the router address without http or https. Compare the SSH fingerprint
with the router's known fingerprint before typing YES. You can specify
--host ADDRESS, --port NUMBER, --user NAME, --key FILE or --fingerprint SHA256:...
The program tries your SSH agent and usual keys, then asks for a password.
With --key it uses that key only. --verify checks the embedded files offline.

If a check fails, stop. Share the error and firmware version with the builder.
Leave out addresses, SSH keys, passwords and device identifiers.

Install only for an agreed hardware trial

Run the same command without --check. Read the slot letters carefully.
Typing INSTALL confirms the installation and restart. Choose a new root
password for OpenWrt (12 to 128 bytes). Store it somewhere safe.

  * The running stock system keeps its settings and login. The installer
    adds the older SuperConsole app to existing LuCI and enables the matching
    radio provider. It leaves the existing SSH service in place.
  * BOTH boot and root in the dormant slot are overwritten, including its
    settings. Installing again from stock also erases that side's settings.
    There is no copy of the previous contents in this installer.
  * OpenWrt 25.12.6, LuCI 26 and SuperConsole start on the new side. This
    development image is unsigned. The installer leaves bootloaders,
    signature partitions and factory provisioning partitions alone.

After restart

Allow five minutes, renew the computer's DHCP lease and open
https://192.168.1.1/ on the direct cable. Sign in as root with the new
password. Expect a new HTTPS certificate and SSH host key on this system.
Check the new SSH identity independently. Do not discard the stock key.

Run the installer with --status against the new address. Look for
"This boot passed the OpenWrt health check". Then check LuCI, Ethernet,
cellular data and the display. The boot check does not require a SIM or
a working WAN connection.

If the first health check times out, the new system tries to restore stock
and reboot. Try the original stock address with the old login. Recovery is
unproven on hardware. A failure before the service starts, a power cut or
a different bootloader may require independent USB recovery. If a write or
verification fails, save the message and get help before restarting or
running the installer again.

Change sides later

Run with --switch --check from the running side. Once both installations
are confirmed, --switch asks for SWITCH and restarts on the other side
without rewriting either image. If a slot no longer matches this release,
the switch is refused. --status just reports the current boot.
