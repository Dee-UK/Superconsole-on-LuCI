# Contributing to Superconsole on LuCI

The people maintaining this repository make project decisions. Contributors can work independently from their own checkout, on their own machines, with or without an AI assistant. No particular Mac, AI session, named operator or central AI approval is required.

Use the current maintainer’s instructions and the repository’s normal GitHub review process. The older design, ownership and qualification documents provide technical background. Their references to named sessions, work assignments, controller locations and past permissions describe the original project. They confer no authority here.

## Start with the task

- Read the [README](README.md), inspect the working tree and review the code and tests for the component you are changing.
- Keep unrelated edits and other contributors’ work intact. Use a branch for changes intended for review.
- Explain changes to shared interfaces, compatibility or behaviour in the pull request. Include what you tested and any remaining hardware checks.

## Keep the product portable

- Share LuCI views and common services across devices. Expose hardware differences through capabilities, radio providers and board adapters. Keep raw modem commands and device paths inside the relevant adapter.
- Maintain the shared OpenWrt baseline and board overlays. Match kernel modules to the kernel, configuration and symbols that produced them.
- Keep build recipes, source changes, tests and input digests together. Package product files through the declared build process. Record significant design changes alongside the [architecture decisions](docs/adr/README.md).
- Use an environment you control or have permission to use. A build controller coordinates jobs in its own environment. Other developers can run independent environments. Access to a shared builder, a private input or a signing identity is separate from permission to contribute code.

## Protect people and devices

- Use a Git account alias and a private commit address. Check both author and committer metadata. Keep personal names, machine paths and device identifiers out of examples, logs and screenshots.
- Keep vendor firmware, SDK contents, private keys, device captures, caches and generated packages outside Git. Use synthetic examples and documented input hashes. Keep the modem directory private.
- Work on hardware only with its owner’s permission. Identify the target and preserve a working recovery route before any write. Distinguish offline checks, simulations and tests on real hardware.
- Maintainers decide when to merge or release. Sign or publish only with permission from the relevant key or release owner.

## Check the change

Run the checks relevant to the affected code. The [README](README.md#build-and-test) lists the build and test commands. For each checkout, enable the repository hook and check the outgoing history.

```sh
git config core.hooksPath .githooks
python3 -I tools/check-architecture.py
python3 -I tools/check-publication.py --all-refs
```

Resolve findings at their source. If a check needs an unavailable input or device, report the gap clearly. A successful build alone does not establish a safe installation.
