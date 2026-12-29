# client/

**Owner: Member D, client and language.**

PWA (Vite + React + TypeScript). Run: `npm install`, then `npm run dev`.
Stack choice: proposed by D; not yet recorded as a team decision (to confirm).

## Mock API

```bash
npm run mock        # port 4010 (PORT=... to change it; then change api.config.json too); the Vite dev server proxies /api to it
npm test            # renderer tests and mock tests
```

`mock/server.mjs` replaces Prism, which cannot take multipart uploads and keeps no state. It validates input, keeps state per `case_id`, and returns only `{key, params}` text using keys from `docs/contracts/message_keys.yaml`.

**Happy path** (one `case_id` all the way):

1. `POST /health/diagnose` (multipart: `field_id`, 1 to 3 `photos`) gives question 1 (`q_lesion_shape`).
2. `POST /health/answer` with `option_id` `spindle`, `oval`, `streak` or `not_sure` gives question 2 (`q_spot_centre`).
3. `POST /health/answer` with `grey_centre`, `dark_uniform` or `not_sure` gives the diagnosis (`blast`, confirmed).
4. `POST /health/plan/{case_id}` issues the plan; `GET /health/plan/{case_id}` returns it.
5. `POST /health/followup` (multipart) then `POST /health/escalate`.

**Forcing a case**: send a `Prefer` header (the client's `prefer` argument already does), comma separated.

| To get | Send |
|---|---|
| Retake (blurry photo) | `Prefer: example=retake` on `diagnose`; retake by sending the same `case_id` |
| Escalation at once | `Prefer: example=escalate` on `diagnose` |
| Escalation after the first answer (so the summary has an answer) | `Prefer: example=escalate_late` on `diagnose` |
| Confident at once | `Prefer: example=diagnosis` on `diagnose` |
| Follow-up result, whatever the answers (without this, the mock follows `engine/docs/followup_rules.md`) | `Prefer: example=improving`, `stable`, `worsening` or `not_treated` on `followup` |
| Any error | `Prefer: code=400`, `404`, `409`, `413` or `422` on any route |
| Slow response | `Prefer: delay=3000` (milliseconds) |
| 409 / 422 / 413 / 404 naturally | second open case on a field; answer out of order; 4 photos or over 5 MB; unknown `case_id` |

**Same problem?** A second `diagnose` on a field with an open case gives `409 OPEN_CASE_EXISTS`. Send it again with `existing_case_id` and `same_problem` (`true` or `false`, as multipart text): `true` resumes that case (`PLAN_ISSUED` becomes `FOLLOW_UP`), `false` supersedes it and starts a new one. Sketch of the dialog: `docs/same_problem_dialog.md`.

`POST /__mock/reset` forgets every farmer and case. `GET /healthz` is mock-only.

## Mock or real server: one setting

The server address lives in **`api.config.json`** and nowhere else. Change `mode` to `"mock"` or `"real"`, then restart `npm run dev`.

```json
{ "mode": "real", "urls": { "mock": "http://127.0.0.1:4010", "real": "http://127.0.0.1:8000" } }
```

- `mode: "mock"`: every call goes to the mock.
- `mode: "real"` (Day 13 build): `GET /healthz`, `POST /health/diagnose`, `POST /health/answer`, `GET /health/cases/{id}` and `/health/plan/{id}` go to the real server. **Followup and escalate stay on the mock**, so the mock must run too (`npm run mock:plans`) for the check-in. The plan screen shows the label "Sample plan" unless the server's reply has the header `X-Plan-Source: generator`. Today the server sends `stub`.

The browser always calls `/api`. The Vite dev server (`vite.config.ts`) forwards each route to the right place, so the backend needs no CORS setting and the phone only ever talks to the laptop's port 5173. In `npm run dev` a line under the header shows `Server: real - connected` (the answer of `GET /healthz`), `... database is down` or `... not reachable`.

### Real server on your phone: exact steps (phone and laptop on the same Wi-Fi)

Use three terminal windows on the laptop, all from the repository root. The laptop's Wi-Fi address below (`192.168.1.2`) is an example: yours is in step 5.

1. **Database and backend** (Navya's server). Database: `docker compose up -d`. Then:
   `.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000`
   Wait about 30 seconds (it loads the model), then check on the laptop: `curl.exe http://127.0.0.1:8000/healthz` must print `{"status":"ok","db":"ok"}`.
   `--host 0.0.0.0` is only needed if another computer calls port 8000 directly. The phone does not: Vite on this laptop forwards for it.
2. **The mock, for the check-in only** (second window): `cd client` then `npm run mock:plans` (port 4010).
3. **Fields.** The real server only accepts a photo for a field that is in its database, and a field has one open case at a time. Make one field per demo run (third window is fine):
   `cd backend` then `..\.venv\Scripts\python ..\client\scripts\new_field.py 3` prints 3 field ids. Note them down.
4. **The app** (third window): in `client\api.config.json` check `"mode": "real"`, then `cd client` and `npm run dev`. It prints `Local:` and `Network:` lines.
5. **The laptop's Wi-Fi address**: `ipconfig`, adapter "Wireless LAN adapter Wi-Fi", line "IPv4 Address" (the `Network:` line of step 4 shows it too). Ignore the VirtualBox, WSL and Docker adapters (for example `192.168.56.1`, `172.20.x.x`): the phone cannot reach them. **Not `localhost` and not `127.0.0.1`**: on the phone that is the phone itself.
6. **Firewall.** Windows blocks incoming connections by default. Open PowerShell **as administrator** once:
   `netsh advfirewall firewall add rule name="Krishimitra dev 5173" dir=in action=allow protocol=TCP localport=5173 profile=private`
   (To remove it later: `netsh advfirewall firewall delete rule name="Krishimitra dev 5173"`.) The Wi-Fi network must be set to **Private** (Settings, Network, Wi-Fi, your network, "Private network"), otherwise the rule does not apply. Port 8000 needs a rule only if you call the backend from another computer.
7. **Phone**: Wi-Fi on the same network (not a guest network: those isolate devices; and switch mobile data off so Android does not pick it). In Chrome open `http://192.168.1.2:5173/?field=<one of the ids from step 3>`.
8. **Check**: the line under the header must say `Server: real - connected`. If it says `not reachable`, the app page loaded but the backend does not answer: look at step 1.
9. **If the page does not open at all on the phone**: on the laptop open `http://192.168.1.2:5173/` in its own browser. Opens there but not on the phone: firewall (step 6), network profile, or a guest network. Does not open on the laptop either: wrong address (step 5) or `npm run dev` is not running.

The photo is sent to `/api/health/diagnose`, so the real server sees it exactly as it would from a field. Photos are compressed on the phone first (about 1 MB).

Escalation on the **mock** (mode `mock` only): open `http://<laptop-ip>:5173/?prefer=example=escalate_late`, take a photo, answer the first question. Add `&district=Kollam` to choose a district for the KVK line. With the real server the escalation comes by itself when the answers do not settle it (answer "Not sure" three times).

What the app does with the real server's answers:

| Server says | App shows |
|---|---|
| `retake` (for example `gate.blurry`) | Retake screen with the reason; the next photo goes to the same case |
| `409 OPEN_CASE_EXISTS` on `diagnose` | "Is this the same problem?" with Yes / No (Day 10) |
| `409` on `answer` (a retry whose first try got through) | `GET /health/cases/{id}`, then the step the case is at now |
| `422` on `answer` and the case still waits for this question | the error text; the same question stays |
| `404` on a case | start over (tips screen) |
| upload done, server still working | "Checking your leaf photo" with a spinner (about 1 second on this laptop) |
| server down, or 5xx / proxy error | "Service is temporarily busy. Please try again shortly." with Retry; the photos stay |
| no answer for 60 seconds (upload) or 20 seconds (other calls) | "The connection took too long." with Retry |

Background photo (paddy field, `src/assets/paddy-field-1280.jpg` and `paddy-field-480.jpg`): own photo.

KVK phone numbers: `data/kvk_contacts.json` is empty on purpose ("TODO: verify from official KVK page"). Fill a name and phone only from the KVK's official page and put that page in `source`.

---

# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `tsrs` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.
