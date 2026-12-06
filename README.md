# KSintel Go — experimental
This isolated branch is a first-stage native Go implementation. The main Python branch and live database are unchanged. The Go build does not use the Python token or database.

## Setup
Choose Go runtime (1.22 or newer), branch go-rewrite, and a **separate Discord test application**. Invite it to a private test server with bot and applications.commands scopes. Set these environment variables in the host secret settings:
- KSINTEL_GO_TEST_TOKEN: separate test bot token (never commit or post it).
- KSINTEL_TEST_GUILD_ID: test server ID.

Run:
```sh
go mod tidy && go test ./... && go build -o ksintel-go . && ./ksintel-go
```

Open /ksintel-go in the test server.

## Implemented
- Guild-scoped slash command, ephemeral menus, TG8/TG9/TG10, eight buildings, all resource totals and original upgrade times.
- Go heap/runtime metrics and goroutine count.
- Planner tests for totals and embed limits.
- No external game API calls.

## Not yet ported
Player/alliance search, map generation, kingdom timeline, scheduled reports, database, production permission settings, standby, stock and custom multi-tier selection.

Costs are copied from Python at 700610df and not independently verified. TG9/10 estimated. This is not a production replacement.
