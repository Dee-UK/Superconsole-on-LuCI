SuperConsole installer for the ZTE MC7510
=========================================

This puts OpenWrt with SuperConsole into the slot your modem is not using, and adds the
SuperConsole app to ZTE's own firmware in the slot it is using. You can change between the two
at any time.

You need
  - a ZTE MC7510 that you have already rooted, running ZTE's firmware (B05), with SSH as root
  - a computer connected to the modem, by cable if you can
  - about 15 minutes with the modem's power left on

Start it
  Windows   Open mc7510-installer.exe. If Windows says it protected your PC, choose
            "More info", then "Run anyway".
  macOS     Control-click mc7510-installer, choose Open, then Open again. If macOS still refuses,
            allow it in System Settings > Privacy & Security.
  Linux     Run ./mc7510-installer in a terminal.
The warnings appear because the program is not signed with a Microsoft or Apple certificate.

It asks for the modem's address, signs in and checks the modem. Nothing changes until you type
INSTALL. It then asks you to choose the SuperConsole password. There is no default password.

What it changes
  - The unused slot is overwritten. If that slot holds something you want, stop here.
  - The slot that is running keeps ZTE's firmware. If OpenWrt does not start properly the first
    time, the modem goes back to it by itself within about ten minutes.
  - OpenWrt is built on the modem from the modem's own system. Your IMEI, serial number, MAC
    addresses and radio calibration are not read out, changed or replaced.

Options
  --check          check the modem and change nothing
  --host ADDRESS   the modem's address
  --port, --user   if SSH does not use port 22 or root
  --key FILE       an SSH private key

Installing again keeps your SuperConsole settings. Start ZTE's firmware first, from the
Reboot page.

mksquashfs 4.6.1 (GPL version 2 or later) runs on the modem during the installation. Its source is
the squashfs-tools 1:4.6.1-1build1 package of Ubuntu 24.04.
