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
| Follow-up result | `Prefer: example=improving` or `example=worsening` on `followup` |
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

The browser always calls `/api`. The Vite dev server (`vite.config.ts`) forwards it to the address for the chosen mode, so the backend needs no CORS setting. In `npm run dev` a line under the header shows `Server: real - connected` (the answer of `GET /healthz`), `... database is down` or `... not reachable`.

### Try it on your phone (phone and laptop on the same Wi-Fi)

1. **Start the backend** (Navya's server), from the repository root. See the root `README.md` for the database. To let another computer reach it, add `--host 0.0.0.0`:
   `.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000`
   Check it on the laptop: `curl.exe http://127.0.0.1:8000/healthz` should give `{"status":"ok","db":"ok"}`.
   - If the backend runs on **another** computer, put that computer's IP in `urls.real` (for example `http://192.168.1.20:8000`). If it runs on **this** laptop, leave `127.0.0.1`: the Vite server on this laptop does the forwarding, the phone never talks to port 8000.
2. **Choose the server**: set `"mode": "real"` in `api.config.json` (or `"mock"`, and run `npm run mock` in a second window).
3. **Start the app**: `npm run dev`. It listens on every network address and prints them: use the `Network` line of the Wi-Fi adapter, for example `http://192.168.1.2:5173/`. Not `localhost`: on the phone that is the phone itself. `ipconfig` shows the same address under "Wi-Fi", "IPv4 Address".
   - The real server only knows fields that are in its database: open the app with `?field=<field id>` (`scripts/e2e_diagnose.sh` prints one). The mock accepts any id.
4. **Open that address in the phone's browser.** The line under the header must say `Server: real - connected`.
5. **Windows firewall**: if the phone cannot open the page, allow Node.js on "Private networks" when Windows asks (or in "Allow an app through firewall"). The phone and laptop must be on the same Wi-Fi, not a guest network that isolates devices.
6. **Escalation screen on the phone**, with the mock (mode `mock`): open `http://<laptop-ip>:5173/?prefer=example=escalate_late`, take a photo, answer the first question. Add `&district=Kollam` to choose a district for the KVK line.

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
