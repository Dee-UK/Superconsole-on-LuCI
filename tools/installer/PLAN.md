# Single installer plan

1. For an E5 with existing recovery SSH, use the A-only path described
   in [ADR-0033](../../docs/adr/ADR-0033-e5-radio-provisioning.md). Start
   on stock B, check the initial image, verify A after reboot and finish
   radio setup on A from the read-only factory filesystem.
   The legacy path accepts an E5 on either stock slot. When starting on A, separate the
   stock B SSH setup and reboot from approval to erase A. Confirm B using
   its new host key, a fresh stock check and all four boot records.
2. Build a single native Go executable per desktop OS and architecture.
   Link the three pinned installer implementations and embed only their
   verified inputs. Keep one set of flags, prompts and SSH host checks.
   Reuse the authenticated connection used to identify the modem.
3. Select a single adapter from a read-only probe. Stop on conflicting
   evidence, unsupported systems or options. Retain each device's full
   admission procedure and final confirmation. Never try a second writer
   after a failed check.
4. Run the stock E5 rehearsal, SSH tests, model routing and refusal tests,
   vet and the architecture audit. Build the five packages, verify contents
   and SHA-256 lists and execute offline verification on native hosts.
   Record authorised hardware trials separately. Distribution stays with the owner.
