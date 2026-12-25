<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# What only the owner can do

No agent does any of this, contacts anybody or marks it as done. None of it is recorded as done here.

**Before the invitation**

- [ ] Confirm with the company that a personal project under AGPL-3.0 may be used at work, and that the ownership of the code is clear.
- [ ] Get the approval of security and IT. Give them the [administrator guide](ADMIN_GUIDE.md).
- [ ] Find out three facts:
  - [ ] which operating systems the colleagues use (only macOS arm64 and Linux x86_64 are supported);
  - [ ] whether managed settings restrict plugin marketplaces or MCP servers;
  - [ ] whether managed settings restrict plugin hooks (this matters only for the companion with notices).
- [ ] Decide on the small gaps that the licence texts of the package still have: one Rust library without a licence file of its own, and
      pieces that the lists leave out ([the gaps](../tooling/DATA_AND_LICENSE_NOTE.md#7-third-party-components)). Have them closed before the
      build is published, or accept them in writing.
- [ ] Approve the published build.
- [ ] Before you use the kit, have it brought up to date with that build. An agent or a maintainer can do this, and you check that it was done:
  - [ ] replace `<tag>` and `<commit>`; the commit is the `sourceCommit` of the release, because the tag has no installer;
  - [ ] run again **every** observed value and example answer, not only the marked steps, and correct what changed
        ([what can change](README.md#what-was-run));
  - [ ] if the build has the companion with notices: keep the conditional texts, say that it is experimental, check them on the build and remove the word
        "conditional". If it has not, or if it has only the inbox events: [what to delete](README.md#the-companion-in-the-build);
  - [ ] remove the marks.
- [ ] Choose a support channel, and decide who answers when you are away.
- [ ] Accept or change the [protocol](PROTOCOL.md): the dates, the stop criteria and the 30 days for deleting what people send. Note that refusals by design count
  for the 30 % criterion, because the usage counts cannot tell them apart.

**The pilot**

- [ ] Choose the people, fill in the [invitation](INVITATION_DRAFT.md) and send it.
- [ ] Read the reports of wrong answers each day, and pause or stop when a criterion says so. You decide if a false `independent-candidate` is confirmed, and you
  write down why.
- [ ] Ask the questions at the end, write the group record and delete what people sent.
- [ ] Decide what comes next.
