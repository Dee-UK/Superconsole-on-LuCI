# Superconsole on LuCI

**[Open the Modem Directory](https://dee-uk.github.io/Superconsole-on-LuCI/)** · [Installer guide](tools/installer/README.md) · [Device profiles](devices/) · [Contributing](AGENTS.md)

SuperConsole adds cellular controls and diagnostics to OpenWrt through LuCI. A common interface uses the features reported by each modem. The source includes the radio services, device support, OpenWrt packages, kernel changes, build recipes and a universal SSH installer.

This engineering repository starts with a single source snapshot. Old Git revisions, issues, draft releases and session notes remain in the original private project. Earlier commit IDs in technical records refer to that archive.

## Choose a starting point

| I want to… | Start here |
| --- | --- |
| Look up a command, message or SBP feature | [Modem directory](Modem%20Directory/) with 4,370 searchable entries, field tables and offline previews |
| Check a router over SSH | [Installer quick start](tools/installer/START-HERE.txt) and [E5 stock recovery mode](tools/installer/E5-KEEP-STOCK.txt) |
| Build the installer | [Build inputs and verification](tools/installer/README.md#build-inputs) and [source pins](tools/installer/sources.sha256.json) |
| Change LuCI or radio behaviour | [Product source](product/superconsole/), [radio engine](product/superconsole/radio/engine/) and [API contracts](product/superconsole/api/) |
| Start MC7523 development | [Arrival notes and open questions](docs/design/MC7523-START.md) · preparation only |
| Work on a device | [Device profiles](devices/), [kernel changes](platform/kernel/), [OpenWrt feed and targets](distribution/openwrt/) |
| Verify or sign an MC7510 application bundle | [Release tools and key handling](lib/releaseauth/README.md) |
| Build or test a change | [Build recipes](build-platform/recipes/), [tools](tools/) and [qualification records](qualification/) |
| Understand design choices | [Architecture](docs/architecture/SuperConsole-Architecture-Blueprint.md), [design notes](docs/design/) and [decisions](docs/adr/README.md) |

## Explore the Modem Directory

[Search the directory in your browser](https://dee-uk.github.io/Superconsole-on-LuCI/) or [compare the whitelist controls](https://dee-uk.github.io/Superconsole-on-LuCI/#SBP-compare). No download or modem connection is required.

For offline use, clone the repository or download and extract the ZIP. Open `Modem Directory/Modem Directory.html` in a browser and keep `sbp.js` and the adjacent `data/` folder in place. Compare the MC7510 P35, Y5 P44 and E5 P39 under **SBP**. The E5 inventory comes from an offline backup. Try searching for `P35 990`, `Y5 1050`, `E5 1211`, `ECACOMB` or `MIPC-040F`. The directory and radio previews work without a connected modem.

```sh
git clone https://github.com/Dee-UK/Superconsole-on-LuCI.git
cd Superconsole-on-LuCI
git config core.hooksPath .githooks
python3 -I tools/check-architecture.py
python3 -I tools/check-publication.py --all-refs
SCBUILD_HOME="$(mktemp -d)" ./scripts/scbuild targets
```

Use Python 3.11 or later. The last command lists targets using a temporary configuration. It does not submit a build. Configure a Git account alias and a private email address before committing. See [AGENTS.md](AGENTS.md) for contribution guidance. You can work from your own machine with or without AI assistance.

## Check a modem

The table describes the **0.5.2 private test installer**. Obtain the matching executable through the private project or build it as described below. It runs on Apple Silicon and Intel macOS, x86-64 and ARM64 Linux, and Windows x86-64. Use a wired connection and verify the SSH host fingerprint.

| Model | Current scope |
| --- | --- |
| [E5-250MA](devices/e5-250ma/) | The recovery-preserving path starts on stock B with SSH and targets A. It finishes radio setup from B after first boot. The legacy mode can modify B. |
| [GreenPacket Y5-210MU](devices/y5-210mu/) | Checks 36 inputs. Development hardware and simulations were tested. Stock installation and first boot remain unverified. |
| [ZTE MC7510](devices/mc7510/) | The installer checks firmware and board compatibility. A prior installation was reported successful. |
| [TP-Link ER701-5G-Outdoor](devices/er701/) | Inventory only. Supports `--check` and `--status`. |

The prebuilt ZIP installs its packaged revision. It requires no SDK or signing key on the user’s computer. It does not fetch newer commits.

From the directory containing the executable, replace `ROUTER` with the actual address. Run only the command for your model. Add `.exe` on Windows.

```sh
# Verify the package locally, without a modem
./superconsole-installer --verify

# Y5, MC7510 or ER701
./superconsole-installer --check --host ROUTER
```

For an E5, follow the [stock B instructions](tools/installer/E5-KEEP-STOCK.txt) from the start. A successful check does not qualify a first boot. Flashing an incompatible image or interrupting a write can leave a device unusable. Keep a tested recovery route.

## Build and test

The universal packer uses the device sources included here and checks their SHA-256 digests. It needs private build inputs and the tools specified in the [installer guide](tools/installer/README.md#build-inputs). Run `tools/installer/pack.sh` from a clean checkout with the three private input directories and `SC_E5_STOCK_ROM` set. It runs tests and creates five ZIPs under the ignored `tools/installer/dist/0.5.2/` directory. Standalone device scripts are retained to maintain those inputs. Some stock application recipes use a separate heritage source archive.

For a local regression check, run the relevant commands from the repository root. Kernel checks need a host C compiler. Radio tests need the pinned Go toolchain and cached modules.

```sh
python3 -I distribution/openwrt/tools/check-locks.py
sh tools/test-kernel-contracts.sh
./tools/test-contract.sh
```

The full radio suite also needs [private inputs](product/superconsole/radio/PRIVATE-INPUTS.lock.json). On an authorised build host set `SCBUILD_NAS_HOST` and `SCBUILD_NAS_ROOT` to the private archive location, then run `python3 -I tools/restore-private-inputs.py radio-engine` and `./tools/test-engine.sh`. Storage names in historical records are aliases.

For firmware builds, use your own configured `scbuild` environment or an authorised shared builder. Each environment manages its own registered worktrees, SDK and archived inputs. A fresh clone does not take over an existing builder. Keep firmware, SDK material, private keys, device captures, compiled packages and build caches outside Git. Review the [licence notes](docs/audit/LICENCE-REVIEW.md) before any redistribution.
