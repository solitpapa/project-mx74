# Qobuz integration — security review and implementation gate

Reference: https://github.com/peykc/qobuz-dl-gui/tree/v1.4.1 (GPL-3.0). Reviewed qopy.py, bundle.py, core.py, routes/auth_routes.py and downloader.py. No code copied from that project. Its playlist, manual replacement, queue and naming UX are useful design references, not authorization to access the service.

## Findings
- The reference client derives application credentials from the Qobuz web bundle rather than a developer credential issued for this integration.
- Its alternate password authentication persists an MD5-derived value usable for authentication; OAuth tokens are stored in configuration. Browser OAuth does not by itself establish authorization of a third-party application.
- Its download path obtains streaming media, and includes parallel download workers. Subscription offline listening is not equivalent to permission for permanent file export. No published safe request threshold was established.
- The Qobuz API terms require developer credentials issued by Qobuz and prohibit their sharing; access can be limited or suspended. See https://static.qobuz.com/apps/api/QobuzAPI-TermsofUse.pdf and https://www.qobuz.com/gb-en/legal/terms.
- Official purchased-file workflow: https://help.qobuz.com/en/articles/10168-how-to-download-albums-tracks-collections-or-complete-works. Partner contact: https://www.qobuz.com/pl-pl/page/annonceurs-partenariats.

## Implemented in this branch
Native navigation tab Qobuz (web) opens the official web player in the user's default browser after an explicit click. No new in-app login, network client, local web server, token, or background Qobuz request. No Qobuz downloads or playlist sync implemented. Build and runtime remain unverified. Main is not modified.

## Next implementation acceptance criteria
- Only use an authorized integration with explicitly documented permissions; no harvested client credentials, playback-to-file extraction, circumvention of geo/access restrictions, or alternate account/proxy fallback.
- Account state isolated from TIDAL; official browser authorization if supported, verified callback state and PKCE if supported, tokens in OS secure storage, no passwords or tokens in logs or CI, explicit logout and token revocation if supported.
- Honor service limits and Retry-After; on authentication/authorization denial suspend affected operations and require user intervention; no automatic retries that bypass denial. No background catalogue crawling.
- Focus on owned playlists and single tracks, explicit user-initiated operations; keep all existing TIDAL features. Support local purchased FLAC import first, then authorized playlist metadata if approved. Normalize provider-scoped identities, credited artist order, flat playlist destination, original quality and embedded lyrics; verify files before publishing, never overwrite by default, prompt for manual replacement, record missing entries separately from duplicate paths.
- Tests: synthetic data only; cancellation, duplicate IDs across providers, partial playlist, destination isolation, file integrity, rejection, permission failures and no credential leakage. Two full offline regression runs and archive verification before release. Never test a real account in cloud CI.

Direct automated Qobuz account integration remains blocked pending documented authorization and verified API capabilities. Do not describe the portal as a complete integration.
