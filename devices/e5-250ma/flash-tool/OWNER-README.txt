SuperConsole for E5-250MA    |    0.2.0    |    Private engineering test

This is the first SSH installer trial. The complete procedure has not been
tested on a physical E5. Keep the kit private. It includes vendor libraries
and development firmware. The desktop utility is unsigned.

Start here

Use wired Ethernet and root SSH on either factory slot of a spare E5.
Both must have the expected factory boot images and a healthy NAND layout.
The stock ROM is OpenWrt 21.02.7 with Linux 5.4.238. A persistent overlay
is required. If B uses a different address, add --stock-b-host ADDRESS.

Extract the ZIP and open a terminal in its folder. Substitute the actual
stock address for ROUTER. In Windows PowerShell use .\e5-installer.exe
in place of ./e5-installer. On macOS and Linux restore execute permission
with chmod +x e5-installer if needed.

    ./e5-installer --verify
    ./e5-installer --check --host ROUTER

The first command checks the embedded files offline. The second checks the
router without uploading or installing anything. Compare the SSH host key
with a trusted record before typing YES. Optional flags include --port 22,
--user root, --key PATH and --fingerprint SHA256:VALUE. Treat each side's
SSH fingerprint independently.

If already on B, skip preparation. From A the read-only check can only
verify the running system and boot layout. PREPARE B is a separate,
persistent change. It attaches and checks B, stages stock configuration
restore, switches to B and restarts. It leaves A intact. You must have the
recovery setup below before preparing B.

Preparation adds a LAN-only, key-only root SSH login on port 22222 on B.
It retains existing B SSH settings and authorized keys. Any existing
authorized keys can also log in on this port. Proceed only if you trust
those keys. The utility saves a new encrypted owner key under .ssh in
your home folder. Keep the printed path, its passphrase and B fingerprint.
If B fails to answer within six minutes, check the LAN address and DHCP.
After B starts use --host ADDRESS --port 22222 --key PATH for a new run,
including --stock-app. Do not repeat preparation or force a slot change.
The B login remains available for future stock access. Remove the
superconsole_b Dropbear section and E5-stock-B-owner public key when
retiring this access, after confirming another way into stock.

After the B checks, review the second confirmation separately.
Installation erases ALL of slot A's boot and root partitions, including A's
settings. It adds the SuperConsole radio tab and a return control to stock
B's overlay, reloads stock web services, changes the next boot and reboots.
A stock web session may end. The existing stock password stays unchanged.

Only proceed with explicit authorisation, stable power, a verified fallback,
a logging UART console and working USB recovery for this unit. Record the
stock address and network settings first. Do not run another update or slot
switch during the procedure. Recovery is manual if the new side fails.

    ./e5-installer --host ROUTER

From A type PREPARE B when ready and follow the key prompts.
On B type INSTALL only when ready to overwrite A. Set a new OpenWrt root password. The computer
sends a salted password hash for the normal OpenWrt configuration restore.
Wait five minutes and renew DHCP. Use wired Ethernet. The expected fresh
OpenWrt address is https://192.168.1.1/ with username root. Check that the
password is required and accepted before connecting the router to any
untrusted network. Verify the fan and boot status before applying load.

    ./e5-installer --status --host 192.168.1.1

OpenWrt A runs OpenWrt 25.12.6, LuCI 26 and SuperConsole with the E5 radio
runtime. Fresh Wi-Fi is disabled. Configure the network and mobile service
as required. To return to stock use System > Boot Slots.

On stock B use the normal stock HTTPS login at its original address.
Advanced > System > Maintenance > Restart into OpenWrt returns to A.
The button uses a second HTTPS endpoint on port 8444. If a certificate
warning appears, verify the certificate against the unit before proceeding.

To open the older SuperConsole radio pages on stock B, run

    ./e5-installer --stock-app --host ROUTER

Use the printed local URL and the stock LuCI root login. SSH port forwarding
and a usable stock LuCI password are required. This can differ from the
vendor web login. Press Enter to end the temporary local connection.
The legacy app includes Status, Carrier Detail, Lock Options, Scan and CA
Whitelisting. Radio changes on stock remain untested. Start with Status.

For this exact pair, --switch --check checks the switch without changing
anything. --switch requires typing SWITCH and requests a reboot. Stock
updates and factory resets may overwrite A or remove the stock additions.
The return button is tied to this A boot image. Recheck before upgrading.

If a check fails, stop. If installation is interrupted, keep power connected,
retain the output and check both slots before rebooting or retrying. A partial
installation may leave the stock app installed or A incomplete. There is no
automatic repair or guaranteed rollback.
