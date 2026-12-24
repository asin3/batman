# 2026-08-28 — Aegis DRONA Production Google OAuth Redirect Analysis

**Repository:** `/media/amit/Phoebus/batman_student`
**Investigation by:** Hermes (HULK Business Analysis Agent), commissioned by Aegis (BA-HANDOFF)
**Scope:** Analysis only. No source code, Streamlit Secrets, Google OAuth configuration, Supabase, or deployment was modified.
**Date:** 2026-08-28

---

## 1. Executive Summary

Production DRONA (`https://drona-one.streamlit.app`, entry point `src/ui/app.py`) sends the Google OAuth flow toward the legacy `https://batman-dd.streamlit.app` deployment because the **redirect URI is read, per deployment, from that deployment's Streamlit Cloud Secrets** (`st.secrets["GOOGLE_REDIRECT_URI"]`), and the DRONA deployment's secrets currently hold the value `https://batman-dd.streamlit.app` — copied verbatim from the legacy Batman-DD production configuration.

This is a **configuration defect, not a source-code defect**. The authentication code in `src/platform/auth/` is architecturally capable of `DRONA → Google OAuth → DRONA`; it derives the redirect URI dynamically from `st.secrets` rather than hard-coding a host. The development fix (commit `ae766b8`, 2026-07-04) replaced a hard-coded `http://localhost:8501` with the dynamic secrets-driven value, which is why local development works against `localhost:8501` while production DRONA is still pointed at the legacy DD host.

Neither `batman-dd.streamlit.app` nor `drona-one.streamlit.app` appears anywhere in the repository or in Git history — the redirect destination lives only in (a) per-deployment Streamlit Secrets and (b) the Google OAuth 2.0 Client configuration. To achieve the intended `DRONA → Google OAuth → DRONA`, two configuration changes are required (plus a Google Cloud Console change):

1. Set the DRONA deployment's Streamlit Secrets so that `GOOGLE_REDIRECT_URI = https://drona-one.streamlit.app` and `GOOGLE_JAVASCRIPT_ORIGIN = https://drona-one.streamlit.app`.
2. In the Google Cloud Console OAuth 2.0 Client used by DRONA, register `https://drona-one.streamlit.app` in **Authorized redirect URIs** and **Authorized JavaScript origins** (adding to, not replacing, the existing `batman-dd` entries, because the legacy deployment must remain functional).

No code change is strictly required. Optional hardening is listed in Section 12. The previously observed Supabase `544 DatabaseTimeout` is **not** causally related to the OAuth redirect (Section 9).

---

## 2. Current Authentication Flow

Trace (from source, on the production Streamlit Cloud runtime):

1. `src/ui/app.py` (DRONA entry) runs `user = authenticate()`.
2. `src/platform/auth/auth_gate.py::authenticate()` calls `login()` (unless `"user"` is already in `st.session_state`).
3. `src/platform/auth/google_auth.py::login()`:
   - Builds the OAuth2 client via `create_google_oauth()` (endpoints hard-coded: `https://accounts.google.com/o/oauth2/v2/auth` and `https://oauth2.googleapis.com/token`; client id/secret from secrets).
   - Calls `oauth.authorize_button(name="Continue with Google", redirect_uri=load_google_config()["redirect_uris"][0], scope="openid email profile", key="google_login")`.
   - On success, decodes the returned `id_token` via `src/platform/providers/google_oauth.py::get_user_info()`.
4. `load_google_config()` (same file, lines 25–59):
   - If `"GOOGLE_CLIENT_ID" in st.secrets` (the Cloud branch): returns a dict where `redirect_uris = [st.secrets["GOOGLE_REDIRECT_URI"]]` and `javascript_origins = [st.secrets["GOOGLE_JAVASCRIPT_ORIGIN"]]`.
   - Otherwise (local branch): reads `secrets/google_oauth.json` from the repository root.
5. `streamlit-oauth` 0.1.14 (`OAuth2Component.authorize_button`) uses that `redirect_uri` in **three** places:
   - The Google authorization URL (`get_authorization_url(redirect_uri=...)`) — this is why Google displays "to continue to batman-dd.streamlit.app".
   - The post-consent callback target — the browser is redirected to `https://batman-dd.streamlit.app?...`.
   - The token-exchange `POST` body (`get_access_token(code=..., redirect_uri=...)`).
6. On the production DRONA deployment, `GOOGLE_CLIENT_ID` is present in secrets, so the Cloud branch always wins and the effective redirect is the value of `GOOGLE_REDIRECT_URI` stored in the DRONA deployment's Streamlit Secrets.

After a successful token exchange, `auth_gate.authenticate()` proceeds to `login_or_register()` (Supabase-backed user profile persistence) and `authorize()` (admin approval gate), then persists the session. These downstream steps are unrelated to the redirect destination.

---

## 3. Expected Authentication Flow

The intended architecture (`DRONA → Google OAuth → DRONA`):

1. User opens `https://drona-one.streamlit.app` (DRONA, `src/ui/app.py`).
2. `authenticate()` renders "Continue with Google".
3. The OAuth authorization URL and callback target are both `https://drona-one.streamlit.app`.
4. Google displays "to continue to drona-one.streamlit.app".
5. After consent, the callback and token exchange complete on the DRONA deployment, and the user is logged into DRONA.

Batman-DD must play no role in DRONA authentication. The legacy `https://batman-dd.streamlit.app` deployment (`src/batman_dd/app.py`, explicitly marked DEPRECATED — "Do not use. Run `streamlit run src/ui/app.py` instead") must not intercept the flow.

---

## 4. Evidence

| # | Evidence | Location | Relevance |
|---|----------|----------|-----------|
| E1 | `redirect_uri=load_google_config()["redirect_uris"][0]` | `src/platform/auth/google_auth.py:119` | The redirect passed to OAuth comes from the config loader. |
| E2 | `"redirect_uris": [st.secrets["GOOGLE_REDIRECT_URI"]]` and `"javascript_origins": [st.secrets["GOOGLE_JAVASCRIPT_ORIGIN"]]` | `src/platform/auth/google_auth.py:42–51` | In Cloud, redirect/origin come exclusively from that deployment's Streamlit Secrets. |
| E3 | Cloud branch selected by `if "GOOGLE_CLIENT_ID" in st.secrets` | `src/platform/auth/google_auth.py:25` | Any cloud deployment with `GOOGLE_CLIENT_ID` set uses secrets; local fallback (`secrets/google_oauth.json`, redirect `http://localhost:8501`) is never reached in Cloud. |
| E4 | `src/ui/app.py` calls `authenticate()` from `src.platform.auth.auth_gate`; no host/redirect/URL literals anywhere in `src/ui/app.py` or `src/platform/auth/` | `src/ui/app.py` (auth line), grep | DRONA itself contains no hard-coded redirect; it inherits whatever `GOOGLE_REDIRECT_URI` the deployment's secrets hold. |
| E5 | `src/batman_dd/app.py` header: "DEPRECATED … Do not use." and it imports `authenticate()` from the **same** `src.platform.auth.auth_gate` | `src/batman_dd/app.py:1–8`, auth import | The legacy DD app shares the identical auth code and therefore reads its own secrets' `GOOGLE_REDIRECT_URI` (also `batman-dd`), so it can complete the intercepted exchange. |
| E6 | `git log -S "batman-dd.streamlit.app"` and `git log -S "drona-one.streamlit.app"` return **no commits** | Git history (all branches) | Neither URL was ever committed; the redirect destination exists only in deployed secrets and the Google OAuth client. |
| E7 | Commit `ae766b8` "authentication issue cloud n local fixed.." (2026-07-04) diff: replaced hard-coded `redirect_uri="http://localhost:8501"` with `redirect_uri=load_google_config()["redirect_uris"][0]` and introduced the `st.secrets` Cloud branch | `git show ae766b8 -- src/platform/auth/google_auth.py` | This is the "development fix" that made the flow work locally (localhost) and introduced per-deployment secrets as the source of truth. |
| E8 | `src/config/settings.py:54` `GOOGLE_REDIRECT_URI = "http://localhost:8501"` is **not** imported by any auth code (only `src/llm/provider_router.py` imports settings) | grep | Dead configuration with respect to authentication; it does not influence the production redirect. |
| E9 | Local dev config `secrets/google_oauth.json` (gitignored): `redirect_uris = ["http://localhost:8501"]`, `javascript_origins = ["http://localhost:8501"]`, `project_id = "fusballin-auth"` | `secrets/google_oauth.json` (secrets redacted) | The working development configuration uses `localhost:8501` only; production was never pointed at `drona-one` in any committed config. |
| E10 | `streamlit-oauth==0.1.14` `authorize_button` sends `redirect_uri` in the auth URL, the callback, and the token-exchange POST | `.venv/.../streamlit_oauth/__init__.py` lines 76–134 | Confirms the same redirect value controls every stage of the flow. |
| E11 | No `secrets.toml`, no `.streamlit/secrets.toml`, no CI/CD, no Docker, no `app.yaml`, no deploy script that could inject or map env config | `find`/`ls` across repo | Secrets are managed directly in the Streamlit Cloud console per app; nothing in the repo overrides them. |
| E12 | `docs/main.md:54` documents deployment as "Desktop-first, local-first, single-user" | `docs/main.md` | The documented deployment model is local-first; the production Streamlit Cloud deployments are not documented, consistent with the DRONA secrets being seeded from the older DD deployment. |

---

## 5. Actual Redirect Source

The effective redirect destination is **Streamlit Cloud Secrets, per deployment**.

Precise chain for the DRONA production app:

1. DRONA runs `login()` → `authorize_button(redirect_uri=load_google_config()["redirect_uris"][0])`.
2. Because `GOOGLE_CLIENT_ID` is present in the DRONA deployment's secrets, `load_google_config()` returns the Cloud branch, where `redirect_uris[0] = st.secrets["GOOGLE_REDIRECT_URI"]`.
3. The DRONA deployment's `GOOGLE_REDIRECT_URI` secret holds `https://batman-dd.streamlit.app` (per the production observation, corroborated by the PO background that the values were copied from the legacy DD configuration; the value is not committed to the repo — see E6).
4. That single value is used for the Google authorization URL, the callback destination, and the token exchange.

Origin attribution: the value originates from the **legacy Batman-DD deployment's configuration** (the "KNOWN PRODUCTION GOOGLE CONFIGURATION" block in the requirement). It reaches DRONA via **Streamlit Secrets copy** — not from source code, not from `.env` (which contains only LLM API keys), not from `src/config/settings.py` (dead config), and not from Google's OAuth client (Google merely validates/echoes the `redirect_uri` the app sends). It is therefore a combination: *legacy config → copied into DRONA's Streamlit Secrets → used at runtime by the shared auth module*.

---

## 6. Configuration Chain

```
DRONA deployment (drona-one.streamlit.app)
  └─ Streamlit Cloud Secrets (per-app, NOT in repo):
        GOOGLE_CLIENT_ID             = <client id>            (selects Cloud branch)
        GOOGLE_CLIENT_SECRET         = <secret>               (redacted)
        GOOGLE_PROJECT_ID            = <project id>           (redacted)
        GOOGLE_AUTH_URI              = https://accounts.google.com/o/oauth2/auth
        GOOGLE_TOKEN_URI             = https://oauth2.googleapis.com/token
        GOOGLE_AUTH_PROVIDER_CERT_URL= https://www.googleapis.com/oauth2/v1/certs
        GOOGLE_REDIRECT_URI          = https://batman-dd.streamlit.app   ← ROOT CAUSE VALUE
        GOOGLE_JAVASCRIPT_ORIGIN     = https://batman-dd.streamlit.app   ← ROOT CAUSE VALUE
        SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY (storage backend; not auth)
  │
  ▼
src/platform/auth/google_auth.py
  └─ load_google_config() → redirect_uris[0] = secrets GOOGLE_REDIRECT_URI
  └─ login() → authorize_button(redirect_uri=that value)
  │
  ▼
streamlit-oauth 0.1.14
  └─ authorization URL   → Google "to continue to batman-dd.streamlit.app"
  └─ callback            → browser lands on https://batman-dd.streamlit.app
  └─ token exchange POST → redirect_uri=https://batman-dd.streamlit.app
  │
  ▼
Google OAuth 2.0 Client (Google Cloud Console)
  └─ Authorized redirect URIs  : includes https://batman-dd.streamlit.app (flow passes Google)
  └─ Authorized JavaScript origins : includes https://batman-dd.streamlit.app
```

Local development chain (working configuration):

```
secrets/google_oauth.json → redirect_uris=["http://localhost:8501"], javascript_origins=["http://localhost:8501"]
src/config/settings.py GOOGLE_REDIRECT_URI = "http://localhost:8501" (dead config, not imported by auth)
```

The legacy `src/batman_dd/app.py` deployment has its own matching secrets (`GOOGLE_REDIRECT_URI = https://batman-dd.streamlit.app`), which is why the intercepted flow can complete its token exchange on the legacy app.

---

## 7. Development vs Production Comparison

| Aspect | Development (working) | Production DRONA (broken) |
|--------|-----------------------|---------------------------|
| Config source | `secrets/google_oauth.json` (local) — no `GOOGLE_CLIENT_ID` in `st.secrets` locally | `st.secrets` (Cloud branch) |
| Redirect URI | `http://localhost:8501` | `https://batman-dd.streamlit.app` |
| JS origin | `http://localhost:8501` | `https://batman-dd.streamlit.app` |
| Google client | Local client (`project_id "fusballin-auth"`) — has `localhost:8501` authorized | The client whose credentials are in DRONA's secrets (client id redacted; **not yet confirmed identical to the local client**) |
| Result | DRONA(local) → Google → DRONA(local) works | DRONA → Google → legacy `batman-dd.streamlit.app` |

The development flow "worked" after commit `ae766b8` (E7) because it switched from a hard-coded redirect to the secrets-driven value and the local secret file points at `localhost:8501`, which is an authorized redirect/origin on the local Google client. The same mechanism, on the DRONA Cloud deployment, resolves to the legacy DD host because that is what the deployment's secrets contain. No committed code differs between the working local flow and the production DRONA flow with respect to the redirect.

---

## 8. Root Cause

**Root cause:** The DRONA production deployment's Streamlit Secrets hold `GOOGLE_REDIRECT_URI = https://batman-dd.streamlit.app` and `GOOGLE_JAVASCRIPT_ORIGIN = https://batman-dd.streamlit.app`, copied from the legacy Batman-DD production configuration. Because `src/platform/auth/google_auth.py` passes `st.secrets["GOOGLE_REDIRECT_URI"]` straight into `streamlit-oauth`'s `authorize_button`, that value drives the Google authorization URL, the post-consent callback, and the token exchange. As a result, Google reports "to continue to batman-dd.streamlit.app" and the OAuth flow (and ultimately the user) is delivered to the legacy Batman-DD deployment instead of `https://drona-one.streamlit.app`.

Why it is a config defect and not a code defect: the code is host-agnostic by design (E1, E2, E7) — it reads the redirect from per-deployment secrets. The only thing wrong is the *value* in the DRONA deployment's secrets. This is corroborated by E6 (the URL exists in no commit), E9 (the only committed/local config targets `localhost`), and the PO background (values "copied from the existing Batman-DD production configuration").

A secondary contributing factor is that the legacy DD deployment was never re-pointed and still runs `src/batman_dd/app.py` with the same auth module and matching secrets (E5), so it is able to complete the intercepted exchange — making the misdirection both visible and functional rather than producing a hard error.

---

## 9. Relationship to Supabase Error

**Not causally related.** Findings:

- Supabase in this application is a **storage** backend, not an authentication provider. `src/config/storage.json` sets `{"backend": "supabase"}`; `SupabaseStorageRepository` reads `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` from secrets and persists JSON blobs (user profiles, student workspaces, and the DD pages' progress/scheduling/notes/debrief data via `StorageRouter`).
- Google OAuth completes **before** any Supabase interaction. The redirect destination is determined purely by the OAuth URL construction (Section 5). Supabase is first touched downstream, in `login_or_register()`/`authorize()` (user profile read/write) and in the DD page services.
- A Supabase `544 DatabaseTimeout` (Postgres connection/pooler timeout) would surface as a **post-login persistence failure** (e.g., profile cannot be read/written, DD data cannot load) — it cannot cause, and is not caused by, the OAuth redirect going to `batman-dd`.
- No occurrence of `544` or `DatabaseTimeout` exists anywhere in the repository other than the requirement document itself; there is no code path that generates or documents this error. The observation is most consistent with it occurring while exercising Supabase-backed features (progress/scheduling/notes/debrief), which are the DD workspaces now inside DRONA — i.e., it is plausibly tied to testing DD functionality (on either deployment), but is independent of the OAuth redirect defect.

---

## 10. Recommended Corrective Action

1. **Fix the DRONA deployment's Streamlit Secrets** (Streamlit Cloud → drona-one app → Settings → Secrets) so that:
   - `GOOGLE_REDIRECT_URI = https://drona-one.streamlit.app`
   - `GOOGLE_JAVASCRIPT_ORIGIN = https://drona-one.streamlit.app`
   - Retain all other keys (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_PROJECT_ID`, auth/token URIs, cert URL, Supabase keys) unchanged.
2. **Update the Google OAuth 2.0 Client** (Google Cloud Console → Credentials → the OAuth client whose id matches `GOOGLE_CLIENT_ID` in the DRONA secrets):
   - Add `https://drona-one.streamlit.app` to **Authorized redirect URIs**.
   - Add `https://drona-one.streamlit.app` to **Authorized JavaScript origins**.
   - **Do not remove** the existing `https://batman-dd.streamlit.app` entries while the legacy deployment must remain functional (per constraints, the legacy deployment is not to be deleted).
3. **Redeploy / verify**: after the secrets change, Streamlit Cloud picks up secret changes on app rerun/restart; a full app restart is the safe verification path. Verify the flow end-to-end on `https://drona-one.streamlit.app` (Google must display "to continue to drona-one.streamlit.app").
4. **Legacy DD role (Section 10 of the requirement):** Batman-DD has **no legitimate remaining role in DRONA authentication**. Its remaining legitimate role is only as a still-live legacy deployment of the DD workspaces; it must simply stop being the OAuth target. Optionally, its deprecation can be completed at the PO's discretion (see Section 15), but nothing in this fix requires deleting it.

---

## 11. Required Configuration Changes

| Location | Change |
|----------|--------|
| DRONA Streamlit Secrets (`drona-one.streamlit.app`) | `GOOGLE_REDIRECT_URI` → `https://drona-one.streamlit.app` |
| DRONA Streamlit Secrets (`drona-one.streamlit.app`) | `GOOGLE_JAVASCRIPT_ORIGIN` → `https://drona-one.streamlit.app` |
| Google Cloud Console — OAuth 2.0 Client | Add `https://drona-one.streamlit.app` to Authorized redirect URIs |
| Google Cloud Console — OAuth 2.0 Client | Add `https://drona-one.streamlit.app` to Authorized JavaScript origins |
| Google Cloud Console — OAuth 2.0 Client | Keep existing `https://batman-dd.streamlit.app` entries (legacy must keep working) |

These are the only changes needed to achieve `DRONA → Google OAuth → DRONA`. No repo file changes are required for the fix.

---

## 12. Required Code Changes, if any

**None required for the fix.** The implementation is architecturally capable of `DRONA → Google OAuth → DRONA` (redirect derived from per-deployment secrets).

Optional hardening (proposed for PO consideration only; **not** required and **not** to be implemented under this task):

1. **Audience verification** in `src/platform/providers/google_oauth.py::get_user_info()`: `id_token.verify_oauth2_token(...)` is currently called **without** an `audience` argument, so the token is not bound to the app's `client_id`. Recommend passing the configured `client_id` as the audience. (Security gap, not the redirect cause.)
2. **Robustness of the secrets branch** in `load_google_config()`: the `try/except: pass` swallows a missing key and then falls through to `secrets/google_oauth.json`, which does not exist on Streamlit Cloud (gitignored) → a confusing `FileNotFoundError`. Recommend explicit key validation.
3. **Optional host-derived redirect** (not recommended as the primary mechanism): deriving the redirect from the request host would have prevented this class of mistake, but Streamlit Cloud's internal request/host behavior makes it fragile; per-deployment secrets remain the correct primary mechanism. Flagging only for completeness.

---

## 13. Security/OAuth Considerations

1. **Same OAuth client, added origins is safe**: adding `drona-one` to the existing client's authorized redirect/origins is the minimal, low-risk path. Do not create a second client unless the PO prefers per-app clients.
2. **Do not remove legacy DD authorizations** until the legacy deployment is decommissioned (or it will break).
3. **Client secret handling**: `GOOGLE_CLIENT_SECRET` must remain a Streamlit secret; it is never committed (repo gitignore excludes `.streamlit/`, `secrets/`, `.env`). No secret values are disclosed in this report.
4. **ID token audience gap** (Section 12, item 1): without audience verification, any Google-issued `id_token` is accepted; while the flow only hands it a token obtained through this app, tightening audience binding is recommended.
5. **Admin-approval gate**: after a successful Google login, `auth_gate.authenticate()` calls `authorize()`, which blocks accounts not yet approved (`status != "ACTIVE"`). Fixing the redirect alone may still leave first-time users "awaiting admin approval" — a separate, expected behavior governed by user provisioning, not by the redirect.
6. **PKCE / state**: `streamlit-oauth` 0.1.14 uses `state` for CSRF protection; the app does not enable PKCE (`pkce` not passed), which is acceptable for this flow but noted.

---

## 14. Confidence Level

| Finding | Confidence |
|---------|-----------|
| Redirect is sourced from `st.secrets["GOOGLE_REDIRECT_URI"]` per deployment | HIGH (source code + library behavior read directly) |
| DRONA's secrets contain `https://batman-dd.streamlit.app` | HIGH (production observation + PO background + absence of the URL in repo/git); exact secret values require console verification |
| The existing Google OAuth client already authorizes `batman-dd.streamlit.app` (flow passes Google without a redirect_uri_mismatch error) | HIGH |
| The app is architecturally capable of `DRONA → Google → DRONA` with no code change | HIGH |
| `src/config/settings.py` does not influence auth | HIGH (no import in auth path) |
| Supabase 544 is unrelated to the OAuth redirect | HIGH |
| Whether the DRONA deployment's `GOOGLE_CLIENT_ID` equals the local dev client (`fusballin-auth`) | UNKNOWN (cannot be read from repo; needs Streamlit Cloud + Google Cloud Console verification) |

Overall: the root cause is established with high confidence; only the exact live secret values and the matching Google client id require console access to confirm byte-for-byte.

---

## 15. Items Requiring Athena/PO Decision

1. **Confirmation of live secret values**: read the DRONA deployment's Streamlit Secrets (`GOOGLE_REDIRECT_URI`, `GOOGLE_JAVASCRIPT_ORIGIN`, `GOOGLE_CLIENT_ID`) to confirm the values cited in this report. Requires Streamlit Cloud console access.
2. **Google OAuth client identity**: confirm which Google Cloud OAuth 2.0 Client the DRONA `GOOGLE_CLIENT_ID` corresponds to, and authorize `drona-one.streamlit.app` on it (Authorized redirect URI + JS origin). Requires Google Cloud Console access.
3. **Legacy deployment disposition**: the legacy `batman-dd.streamlit.app` must be left intact per constraints, but the PO should decide its future (keep as-is, or eventually decommission). While it lives, keep its Google authorizations.
4. **Admin-approval model**: confirm whether first-time Google sign-ins on DRONA should remain gated by admin approval, or whether self-registration should be enabled — separate from, but downstream of, the redirect fix.
5. **Optional hardening** (Section 12): whether to add id-token audience verification and secrets-branch validation.
6. **Documented deployment model**: `docs/main.md` states "Desktop-first, local-first, single-user," which does not reflect the live Streamlit Cloud DRONA deployment; the PO may want the master context updated to document the production cloud deployment and its per-app secret configuration to prevent recurrence.
