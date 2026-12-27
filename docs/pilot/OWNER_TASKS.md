<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# What only the owner can do

No agent does any of this, contacts anybody or marks it as done. None of it is recorded as done here.

**Before the invitation**

- [ ] Confirm with the company that a personal project under AGPL-3.0 may be used at work, and that the ownership of the code is clear.
- [ ] Get the approval of security and IT. Give them the [administrator guide](ADMIN_GUIDE.md).
- [ ] Find out two facts:
  - [ ] which operating systems the colleagues use (only macOS arm64 and Linux x86_64 are supported);
  - [ ] whether managed settings restrict plugin marketplaces or MCP servers. A limit on hooks does not matter for this release: it has none.
- [ ] Decide on the small gaps that the licence texts of the package still have: one Rust library without a licence file of its own, and
      pieces that the lists leave out ([the gaps](../tooling/DATA_AND_LICENSE_NOTE.md#7-third-party-components)). The data and licence note states both. Have
      them closed before you invite anybody, or accept them in writing.
- [ ] Approve the published build.
- [ ] Check that the kit is up to date with that build. An agent put in the tag and the commit, ran the observed values and example answers again on
      2026-12-27 and corrected what changed; [what was run](README.md#what-was-run) says it, with what could not be run.
- [ ] Choose a support channel, and decide who answers when you are away.
- [ ] Accept or change the [protocol](PROTOCOL.md): the dates, the stop criteria and the 30 days for deleting what people send. Note that refusals by design count
  for the 30 % criterion, because the usage counts cannot tell them apart.

**The pilot**

- [ ] Choose the people, fill in the [invitation](INVITATION_DRAFT.md) and send it.
- [ ] Read the reports of wrong answers each day, and pause or stop when a criterion says so. You decide if a false `independent-candidate` is confirmed, and you
  write down why.
- [ ] Ask the questions at the end, write the group record and delete what people sent.
- [ ] Decide what comes next.
