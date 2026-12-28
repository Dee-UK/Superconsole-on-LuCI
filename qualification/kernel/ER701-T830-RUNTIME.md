# ER701 T830 modem runtime: heritage structure and product packaging plan

5 December 2026, nsmith1979 / ER701 — `nsmith1979/er701-bringup` (Claude session). Design record. No device
action. nsmith1979 allowed this session to read his private copies of the heritage start-up scripts.
Vendor binaries were not read, and no private value is reproduced here.

## Heritage structure (observed from nsmith1979's private script copies and process list, 4 Dec capture)

- **Start-up.** `/etc/init.d/er701-modem` (procd, START=19) starts one owner,
  `/usr/libexec/er701-modem-private`, a heritage static binary. The service is gated on the exact
  heritage kernel release, root id, `bootslot=b` and `/opt/er701-modem-private/root`. It never
  respawns ("a failed modem boot is evidence").
- **Processes.** The owner runs the vendor daemons from the private root: `ccci_fsd 0 0 100`,
  `ccci_rpcd_com 0` and `ccci_mdinit 0` (see the ELF closure in `ER701-STARTUP-RECOVERY.md`).
  `er701-modem-events` loads `/usr/lib/libmipc_msg.so` by path.
- **Private state, `/opt/er701-modem-private/`.**
  - `root/`: the vendor ABI island, including `mnt/vendor/{nvdata,nvcfg,protect_f,protect_s,nvram,mdota,mdota2}`.
  - `firmware/md1img-b.bin`: an 83,886,080-byte copy of the slot B modem image, hash-pinned to
    the `md1img_b` partition.
  - `policy/`, `logs/`, and a `provisioned` marker.
- **Provisioning.**
  - `er701-modem-provision` imports a user-approved, hash-pinned snapshot of the per-unit modem
    NV state, once, into `root/mnt/vendor/`. It refuses any path outside that boundary.
  - `er701-modem-provision-firmware` imports the captured modem image as private data, never as
    a partition. The modem therefore runs against a private copy of its NV state, and the
    factory NV partitions are never written.

## Product plan

1. **`modem-runtime-t830`**, a private platform runtime package. It follows `modem-runtime-rg500l`
   and is selected only by `devices/er701/distribution.toml`.
   - The payload is the hash-pinned vendor island (`ccci_fsd`, `ccci_mdinit`, `ccci_rpcd_com`,
     `nvram_daemon`, libccci, libnvram, libfile_op, libmipc_msg, and the stock musl, libgcc_s,
     libubox and libuci).
   - It comes from a private CAS input, installed byte for byte (no strip). It is never committed.
2. **An owned procd supervisor.** It starts the vendor daemons in the heritage order with the
   island's loader, never respawns blindly, and publishes lifecycle state.
   - It is gated on capabilities (CCCI device present, private state provisioned), not on a
     kernel release string or a heritage root id.
   - The heritage owner binary is imported only with a provenance manifest, if at all.
3. **Per-unit modem state stays on the unit**, never in an image.
   - **Decision (nsmith1979, device owner, 7 Dec 2026):** (a) for bring-up: the private copy lives in
     the fstools overlay and is re-provisioned after each `rootfs_b` write; (b) for the product:
     a dedicated label-addressed persistent location that survives product updates, designed
     once the modem boots.
   - Factory NV partitions remain read-only either way.
4. **Modem image.** Read the `md1img_b` partition read-only, by label, at start-up, instead of
   keeping an 80 MiB copy. This needs the vendor `ccci_mdinit` image-path behaviour confirmed.
5. **Data session and measurements.** The T830 provider in `superconsole-radiod`
   (`providers/t830`), ported from the heritage MIPC services. This is pending read access to
   the heritage repository (owner request, issue #1, 7433286805).

## Observed, 7 December 2026 (heritage overlay inventory and product kernel)

Read-only, on the local build VM, from nsmith1979's private heritage slot-B image (overlay after the
SquashFS). Names and sizes only; no file content, hash or per-unit value is reproduced.

- **Vendor island** `/opt/er701-modem-private/root/`: `usr/bin/ccci_fsd`, `ccci_mdinit`,
  `ccci_rpcd_com`, `nvram_daemon` (musl, dynamically linked against the island's own `libccci`,
  `libnvram`, `libfile_op`, `libuci`, `libubox`, `libgcc_s`, `libc.so`); `usr/lib/libmipc_msg.so`;
  heritage MIPC/AT tools beside them (`er701-modem-session`, `-observer`, `-events`, `-control-at`,
  `-radio-at`, `-radio-measurements`, `-scan-native`, `-sms-probe`). Per-unit state under
  `mnt/vendor/{nvdata,nvram,nvcfg,protect_f,protect_s,mdota,mdota2}` (about 59 MiB).
- **Owner** `/usr/libexec/er701-modem-private` and `/usr/libexec/er701-modem-events`: heritage
  static aarch64 binaries with debug info. They reference `/dev/block/md1img(_b)`, `nvram`,
  `proinfo`, `/sys/kernel/ccci/boot`, `/run/er701-owned/`, the island root and the private
  firmware copy.
- **Firmware copy** `firmware/md1img-b.bin`, 83,886,080 bytes; also `ca-deployments/` (carrier
  aggregation policy staging) and `logs/`.
- **Product kernel** (`er701-product1-ccci-present-20261207.json`): CCCI and CCMNI are built in
  and bound; `/sys/kernel/ccci/boot` reads `md1:0`; `ccci_*` device nodes and `ccmni0..20`
  exist; `md1img_b` is 163,840 sectors, the size of the private copy. No kernel change is needed
  before a first modem start.

## Inputs

- The private vendor island: extracted read-only, on the local build VM, from nsmith1979's private copy
  of the heritage slot-B root (`er701-work/private/heritage-slot-b/heritage-rootfs_b.img`, hashes
  in its `SHA256SUMS`), with a private per-file hash manifest. Only names, sizes and hashes may
  appear in records; the files never enter Git, issues or chat.
- The heritage sources for the owner and provider (access requested).

No modem start, NV write or slot change is part of this record.
