# OpenHoD's room server

Makes room codes and hands out Cloudflare's relay passes, so that players find each other without seeing each other's address.
What it answers: `docs/research/OPENHOD_ROOM_CODE_INTERFACE.md`; why and what it costs: `our own notes`.

| File | What |
|---|---|
| `worker.mjs` | the server; runs at Cloudflare |
| `dev.mjs` | the same on this PC, without Cloudflare or any package: `node tools/roomserver/dev.mjs --port 8787` |
| `test_roomserver.py` | the test |
| `make_sealing_vectors.py`, `sealing_vectors.json` | known answers for the encryption between the players |
| `online.py` | puts it online, turns it off and on, takes it away |
| `test_emulator.mjs`, `emulator_worker.mjs` | the same test in Cloudflare's own runtime (needs miniflare in work/roomserver_npm) |

**Online** (`online.py status` says with which limits); OpenHoD 1.0.0 and its HoD Tools are the first with its address. Its secrets
(`TURN_KEY_ID`, `TURN_KEY_SECRET`, `ACCOUNT_ID`, `ANALYTICS_TOKEN`, `COUNT_WORD`) come from git-ignored files in work/relay_trial and never into a file here.

Limits and the monthly stop stand at the head of `worker.mjs` and in the relay plan, section 4.3. Without a fresh usage figure the server closes by itself.
