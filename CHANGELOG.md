# Changelog

Release notes for VassilFlow. [RELEASING.md](RELEASING.md) describes how a
release section is written.

## [Unreleased]

### Added

- The side panel of a chat shows the changes of each request, the files and the
  steps of the agent, and runs the program of the chat (**Try it**).
- The Work, Inbox, Agents and **Improve requests** pages share one layout. Items
  and experiments can be deleted from their lists.
- Models carry an optional `provider` label. The agent, team and work pages show
  where each model comes from: a provider, or this computer.

### Changed

- The bundled memory backend is now called `vassilmem`. Set
  `memory.manager_class: vassilmem`; the former value `deermem` still selects it.
  A standalone installation reads `VASSILMEM_DATA_DIR` and stores its data in
  `~/.vassilmem`.

### Fixed

- A team no longer stops with "plan was rejected twice" when parts end while its
  lead changes the plan.
- Claude 5.5 and later no longer refuse a chat's next message with HTTP 400
  "Invalid signature in thinking block".
- The agent form shows the descriptions of the sub-agents again.
