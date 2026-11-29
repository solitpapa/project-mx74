# Qobuz integration — security review and implementation gate

Reference: https://github.com/peykc/qobuz-dl-gui/tree/v1.4.1 (GPL-3.0). Reviewed qopy.py, bundle.py, core.py, routes/auth_routes.py and downloader.py. No code copied from that project. Its playlist, manual replacement, queue and naming UX are useful design references, not authorization to access the service.

## Findings
- The reference client derives application credentials from the Qobuz web bundle rather than a developer credential issued for this integration.
- Its alternate password authentication persists an MD5-derived value usable for authentication; OAuth tokens are stored in configuration. Browser OAuth does not by itself establish authorization of a third-party application.
- Its download path obtains streaming media, and includes parallel download workers. Subscription offline listening is not equivalent to permission for permanent file export. No published safe request threshold was established.
- The Qobuz API terms require developer credentials issued by Qobuz and prohibit their sharing; access can be limited or suspended. See https://static.qobuz.com/apps/api/QobuzAPI-TermsofUse.pdf and https://www.qobuz.com/gb-en/legal/terms.
- Official purchased-file workflow: https://help.qobuz.com/en/articles/10168-how-to-download-albums-tracks-collections-or-complete-works. Partner contact: https://www.qobuz.com/pl-pl/page/annonceurs-partenariats.

## Implemented in this branch
The separate native workspace patch now adds a Qobuz tab, local file selection, playlist destination name using the existing Waves download-folder setting, bounded sequential FLAC import, progress, cancellation after the current file, duplicate detection and exact-byte preservation. The official web player is still opened externally on explicit click. Local integrity testing requires a trusted installed `flac` executable (PATH or standard macOS package-manager locations). No provider session, online playlist browsing, remote download, account login, or replacement search is implemented. The native workspace is under validation (run 46255202960), not released; the separately published B14 TIDAL-only artifact is unchanged. Main is not modified.

## Next implementation acceptance criteria
- Only use an authorized integration with explicitly documented permissions; no harvested client credentials, playback-to-file extraction, circumvention of geo/access restrictions, or alternate account/proxy fallback.
- Account state isolated from TIDAL; official browser authorization if supported, verified callback state and PKCE if supported, tokens in OS secure storage, no passwords or tokens in logs or CI, explicit logout and token revocation if supported.
- Honor service limits and Retry-After; on authentication/authorization denial suspend affected operations and require user intervention; no automatic retries that bypass denial. No background catalogue crawling.
- Focus on owned playlists and single tracks, explicit user-initiated operations; keep all existing TIDAL features. Support local purchased FLAC import first, then authorized playlist metadata if approved. Normalize provider-scoped identities, credited artist order, flat playlist destination, original quality and embedded lyrics; verify files before publishing, never overwrite by default, prompt for manual replacement, record missing entries separately from duplicate paths.
- Tests: synthetic data only; cancellation, duplicate IDs across providers, partial playlist, destination isolation, file integrity, rejection, permission failures and no credential leakage. Two full offline regression runs and archive verification before release. Never test a real account in cloud CI.

Direct automated Qobuz account integration remains blocked pending documented authorization and verified API capabilities. Do not describe the portal as a complete integration.

## Product requirements confirmed 2026-11-29
- Browser authorization is the only acceptable external step: the user signs in on Qobuz's own domain, then returns to Waves through a registered and validated callback. No password collection or embedded browser password form in Waves. Do not equate opening the web player with a successful sign-in.
- Native Waves Qobuz workspace: own playlists, single-track lookup, explicit authorized download/import queue, per-track progress, cancellation, Download Missing, Redownload with confirmation, Find Replacement with manual selection, and missing/duplicate reporting. No separate Qobuz GUI process or web dashboard for these operations.
- Preserve original FLAC resolution and metadata where permanent file export is explicitly authorized; no conversion from lower quality to represent Hi-Res. Use existing destination settings and flat playlist directories. Keep TIDAL and Qobuz account state and provider identities isolated.
- Release gate: two matching full offline regression runs including new Qobuz tests, macOS ARM64 package/ZIP integrity and signature verification, and separate local validation using an authorized account before claiming live functionality. Do not expose credentials in a public repo or cloud CI.
- Browser authentication alone does not grant application API credentials or permanent-file export rights; verify both before enabling live provider operations. A Qobuz web-player button is not a completed native integration.
