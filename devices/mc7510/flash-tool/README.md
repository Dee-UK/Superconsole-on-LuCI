# MC7510 installer

Puts OpenWrt with SuperConsole into the unused slot of a rooted MC7510 over SSH, and the
SuperConsole app beside ZTE's firmware in the running slot. One program for the owner's computer,
for Windows, macOS (Apple silicon and Intel) and Linux. The reasons are in
[ADR-0033](../../../docs/adr/ADR-0033-mc7510-installer.md), the owner's instructions in
[OWNER-README.txt](OWNER-README.txt), the test record in
[MC7510-INSTALLER.md](../../../qualification/openwrt/MC7510-INSTALLER.md).

## Build a new version

```sh
./pack.sh --app PATH                # a new app release: the release tar, its sealed bundle or its folder
./pack.sh --app PATH --stock PATH   # and a new app for ZTE's side
./pack.sh                           # a change to the installer only
```

It takes about 20 seconds, raises the version number and writes one zip per system to
`dist/VERSION/` with `SHA256SUMS`. Then commit `release.json`, which pins the exact files.
Register a new app release in the CAS too, so that another computer can fetch it by hash.

`pack.sh` stops if

- a release differs from its own manifest, or the network owner is not the one the app names
- the network owner cannot start on a new modem (before 0.5.2)
- any file, name or compressed member has a value from the private identity list, a private key or
  a password hash

The identity list holds what must never be shipped: the development modem's serial, IMEI, SIM and
MAC numbers and SSH keys. `identity.sh` makes it. It stays outside Git at
`~/SuperConsole/control/mc7510-identity.txt`, or where `MC7510_IDENTITY` points.

## How it works

| Part | Does |
|---|---|
| `cmd/install` | Talks to the owner, checks the modem's answers, hashes the password on the computer, runs the steps |
| `internal/modem` | SSH, and `Assess`, which decides whether the modem may be installed |
| `modem/modem.sh` | The steps on the modem, with ZTE's own tools. Finds the running slot and every partition by name |
| `modem/edit-root.lua` | Makes the changed files from ZTE's root. Each edit must match exactly once, or the installation stops |
| `cmd/pack` | The packer behind `pack.sh` |

Steps: check, confirm, choose the password, send the files, build the root from the running slot,
install the app on ZTE's side, mark the other slot unbootable, copy ZTE's matching firmware to it,
write and read back the root, prepare `/data`, give the new slot one try, restart, report.

## Test

```sh
go test ./...
../tests/test-edit-root.sh UNPACKED_ZTE_ROOT
sudo unshare … ../tests/test-flash-tool.py …   # in the build VM; see the file
```
