//go:build operatortool

package mc7510

// A separate service preserves existing SSH init scripts and host identities.
// /usr/libexec is a read-only bind mount on MC7510 firmware. Recreate its
// contents in tmpfs on each boot, then expose the persistent SFTP executable.
const mcSFTPInit = `#!/bin/sh /etc/rc.common
START=94
STOP=11
start() {
 local target=/tmp/modemctl-libexec
 test -x /etc/dropbear/sftp-server || return 1
 if [ -d "$target" ] && [ "$(stat -c '%d:%i' "$target")" = "$(stat -c '%d:%i' /usr/libexec)" ]; then
  /usr/libexec/sftp-server -Q requests >/dev/null
  return $?
 fi
 # Preserve an independently installed or firmware-provided server.
 if [ -e /usr/libexec/sftp-server ]; then
  /usr/libexec/sftp-server -Q requests >/dev/null
  return $?
 fi
 mkdir -p "$target" || return 1
 cp -a /usr/libexec/. "$target/" || return 1
 cp /etc/dropbear/sftp-server "$target/sftp-server" || return 1
 chmod 755 "$target/sftp-server" || return 1
 "$target/sftp-server" -Q requests >/dev/null || return 1
 mount --bind "$target" /usr/libexec || return 1
 /usr/libexec/sftp-server -Q requests >/dev/null
}
`

func mcSFTPInstallScript(staged string) string {
	return "set -e\n" +
		"test ! -e /usr/libexec/sftp-server\n" +
		"test ! -e /etc/dropbear/sftp-server\n" +
		"test ! -e /etc/init.d/modemctl-sftp\n" +
		"chmod 755 " + shellQuote(staged) + "\n" +
		shellQuote(staged) + " -Q requests >/dev/null\n" +
		"mkdir -p /etc/dropbear\n" +
		"cp " + shellQuote(staged) + " /etc/dropbear/sftp-server\n" +
		"chmod 755 /etc/dropbear/sftp-server\n" +
		"printf '%s' " + shellQuote(mcSFTPInit) + " > /etc/init.d/modemctl-sftp\n" +
		"chmod 755 /etc/init.d/modemctl-sftp\n" +
		"/etc/init.d/modemctl-sftp start\n" +
		"/etc/init.d/modemctl-sftp enable\n" +
		"/usr/libexec/sftp-server -Q requests >/dev/null\n" +
		"sync\necho SFTP_OK\n"
}
