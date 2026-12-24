Task: Analyze the current production DRONA Google OAuth redirect issue.

Report location:

/media/amit/Phoebus/batman_student/docs/

Report filename:

2026-08-28_aegis_drona_production_auth_analysis.md


BACKGROUND

Batman Student is now presented to users as DRONA.

CPS-001 unified Google authentication.
CPS-002 unified Batman-DD functionality into the DRONA application/workspace architecture.

The intended architecture is:

DRONA
  ↓
Google OAuth
  ↓
DRONA

Batman-DD must NOT act as an authentication gateway for DRONA.

The live Batman master context confirms:

- DRONA entry point: src/ui/app.py
- Google OAuth implementation: src/platform/auth/
- Batman-DD modules: src/batman_dd/
- CPS-001 unified Google authentication.
- CPS-002 unified the DRONA workspace.
- Actual repository state is authoritative over historical assumptions.


CURRENT PRODUCTION OBSERVATION

Production DRONA:

https://drona-one.streamlit.app

When the user clicks "Continue with Google", Google displays:

"to continue to batman-dd.streamlit.app"

After selecting the Google account, the flow reaches:

https://batman-dd.streamlit.app

This is the legacy standalone Batman-DD Streamlit deployment.

The merged DRONA deployment is:

https://drona-one.streamlit.app

and uses:

src/ui/app.py


KNOWN PRODUCTION GOOGLE CONFIGURATION

The following values were copied from the existing Batman-DD production configuration:

GOOGLE_AUTH_URI =
https://accounts.google.com/o/oauth2/auth

GOOGLE_TOKEN_URI =
https://oauth2.googleapis.com/token

GOOGLE_REDIRECT_URI =
https://batman-dd.streamlit.app

GOOGLE_JAVASCRIPT_ORIGIN =
https://batman-dd.streamlit.app

Do NOT assume these values are correct for DRONA merely because they came from the existing DD deployment.


PREVIOUS DEVELOPMENT CONTEXT

The Google authentication flow was previously corrected during development as part of the Batman/DRONA work.

The merged DRONA code was subsequently deployed to production.

The legacy Batman-DD production deployment was not separately redeployed as part of CPS-002.

The current production behaviour therefore needs to be traced against the actual repository/configuration state rather than inferred from the historical DD setup.


INVESTIGATION OBJECTIVE

Determine the exact reason production DRONA sends the Google OAuth flow toward:

https://batman-dd.streamlit.app

instead of completing authentication for:

https://drona-one.streamlit.app


INVESTIGATE

1. Inspect:

src/ui/app.py

and:

src/platform/auth/

2. Trace the complete Google OAuth authorization flow.

3. Identify exactly where the redirect URI is obtained and used.

4. Determine whether the effective redirect destination comes from:

- source code
- Streamlit Secrets
- Google OAuth client configuration
- environment/configuration
- legacy Batman-DD configuration
- or a combination.

5. Compare the current production configuration with the working development configuration where evidence is available.

6. Inspect Git history where necessary to identify the authentication change that made the development flow work.

7. Determine whether DRONA's current implementation is architecturally capable of:

DRONA → Google OAuth → DRONA

or whether code changes are required.

8. Determine whether the existing Google OAuth client can support DRONA directly.

9. Identify any required Authorized Redirect URI / Authorized JavaScript Origin changes in Google OAuth configuration.

10. Determine whether Batman-DD has any legitimate remaining role in DRONA authentication.

11. Determine whether the previously observed Supabase 544 DatabaseTimeout is relevant to the current DRONA authentication problem or was caused by testing the separate legacy Batman-DD deployment.


IMPORTANT DISTINCTION

Do not confuse these two deployments:

1. DRONA:

https://drona-one.streamlit.app
→ src/ui/app.py

2. Legacy Batman-DD:

https://batman-dd.streamlit.app
→ src/batman_dd/app.py

The legacy DD deployment must not be treated as the DRONA production application.


CONSTRAINTS

Analysis only.

Do NOT:

- modify source code
- modify Streamlit Secrets
- modify Google OAuth configuration
- modify Supabase
- redeploy anything
- delete the legacy Batman-DD deployment
- implement a fix

No production change is authorized by this task.


REQUIRED REPORT

Save the report exactly here:

/media/amit/Phoebus/batman_student/docs/2026-08-28_aegis_drona_production_auth_analysis.md


Report sections:

1. Executive Summary
2. Current Authentication Flow
3. Expected Authentication Flow
4. Evidence
5. Actual Redirect Source
6. Configuration Chain
7. Development vs Production Comparison
8. Root Cause
9. Relationship to Supabase Error
10. Recommended Corrective Action
11. Required Configuration Changes
12. Required Code Changes, if any
13. Security/OAuth Considerations
14. Confidence Level
15. Items Requiring Athena/PO Decision


FINAL REQUIREMENT

Do not merely recommend changing GOOGLE_REDIRECT_URI.

First establish, with evidence, why the current production flow uses batman-dd.streamlit.app and what configuration/code change is actually required to achieve:

DRONA → Google OAuth → DRONA.

Return the completed analysis report only. No implementation.
