# SupportOps AI Customer Portal Auth Contract

Date: July 18, 2026
Project root: `/home/mithon-hossain/projects/supportops-ai`
Scope: current auth/session audit for Customer Portal Slice 1

## Executive Summary

The backend already supports bearer-token authentication for all active users, including `customer` users. There is no separate staff-only login API at the backend layer.

The frontend, however, is currently built as a staff console:

- login copy says "Use your SupportOps staff account"
- bearer tokens are stored in `localStorage`
- session restoration happens entirely in the browser
- there is no refresh-token flow
- there is no middleware-based route protection
- the dashboard auth provider redirects authenticated `customer` users to `/forbidden`

This means customer authentication is technically possible today, but the frontend session behavior assumes authenticated users are staff.

## Current Login Behavior

Backend:

- `POST /auth/login` in [backend/app/api/v1/auth.py](/home/mithon-hossain/projects/supportops-ai/backend/app/api/v1/auth.py:37)
- accepts `OAuth2PasswordRequestForm`
- delegates to `AuthService.create_login_token(...)`
- returns:
  - `access_token`
  - `token_type = "bearer"`
  - `expires_in`

Frontend:

- login page in [frontend/src/app/login/page.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/login/page.tsx:17)
- submits email/password to `loginRequest(...)`
- stores returned bearer token in `localStorage`
- redirects to:
  - `next` query param if present
  - otherwise `/dashboard`

Observed behavior:

- there is no role-aware post-login branch on the login page itself
- the default redirect target is always the staff dashboard

## Token Issuance

Backend token enforcement:

- bearer extraction uses `OAuth2PasswordBearer(tokenUrl="/auth/login")` in [backend/app/core/dependencies.py](/home/mithon-hossain/projects/supportops-ai/backend/app/core/dependencies.py:16)
- access token decoding happens in `get_current_user(...)`
- decoded token subject must be a valid user UUID
- inactive or missing users are rejected

Implications:

- backend authorization is token-based only
- there is no server session table
- there is no cookie session

## Refresh Token Behavior

Current state:

- no refresh token schema found
- no refresh endpoint found
- no token rotation flow found
- no silent re-auth flow found

Implication:

- once the access token expires, the frontend receives `401`
- the frontend clears the stored token and redirects to `/login`

## Token Storage

Current storage location:

- `localStorage` via `tokenStore` in [frontend/src/lib/api/auth.ts](/home/mithon-hossain/projects/supportops-ai/frontend/src/lib/api/auth.ts:1)

Behavior:

- staff sessions read/write `supportops.staff.session`
- customer portal sessions read/write `supportops.customer.session`
- legacy `supportops.session` is removed during staff token writes/clears to avoid cross-portal token contamination

Security note:

- the app itself already acknowledges this is MVP-only behavior
- this is browser-storage bearer auth, not HTTP-only cookie auth

## Session Restoration

Current state:

- session restoration is client-side only
- `AuthProvider` reads token from `localStorage` in [frontend/src/providers/auth-provider.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/providers/auth-provider.tsx:22)
- if a token exists, it calls `/auth/me`
- query state is cached in React Query

Implications:

- no SSR-authenticated session exists
- initial route gating depends on client hydration
- a valid browser token survives refreshes because it stays in `localStorage`

## Logout Behavior

Current logout path:

- `logout()` in [frontend/src/providers/auth-provider.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/providers/auth-provider.tsx:36)

Behavior:

- clears `localStorage` token
- clears React Query cache
- redirects to `/login`

Current gap:

- no backend logout endpoint
- no token revocation

## Redirect Behavior

Current frontend gating:

- dashboard routes are wrapped by `AuthProvider` in [frontend/src/app/dashboard/layout.tsx](/home/mithon-hossain/projects/supportops-ai/frontend/src/app/dashboard/layout.tsx:1)
- if no token exists, provider redirects to `/login?next=<pathname>`
- if `/auth/me` returns a `customer` role, provider redirects to `/forbidden`

Important current fact:

- there is no `frontend/src/middleware.ts`
- there is no `frontend/middleware.ts`
- route protection is not edge-enforced

Implication:

- all current role-based redirect behavior is client-side

## Customer Role Behavior

Backend:

- `UserRole.CUSTOMER` is a first-class role in [backend/app/models/user.py](/home/mithon-hossain/projects/supportops-ai/backend/app/models/user.py:13)
- customer users can authenticate if active
- customer authorization is supported across multiple backend services

Frontend:

- login UI messaging is staff-specific
- authenticated customers are redirected away from `/dashboard`
- the current authenticated shell assumes staff tooling, staff navigation, and staff operations

Conclusion:

- customer users can currently authenticate at the API level
- the frontend assumes all authenticated app-shell users are staff

## Claim Exchange Design

Recommended design for Customer Portal Slice 1:

- keep the existing backend user/token system
- do not create a parallel auth stack
- add a customer continuation exchange that converts secure intake access into the same existing bearer-token model

Recommended contract shape:

- support request returns a secure continuation artifact
- customer visits a portal claim link or enters a claim token
- backend verifies:
  - ticket ownership
  - customer identity linkage
  - claim token expiry and one-time or bounded-use policy
- backend returns the normal bearer access token for the linked `customer` user

Why this fits the current architecture:

- reuses `User`, `Customer`, and `POST /auth/login` token semantics
- avoids a second session system
- keeps authorization centralized in existing user-role logic

## Security Constraints

- do not introduce anonymous long-lived ticket access
- do not expose raw ticket IDs without a scoped claim or authenticated customer session
- do not let customer portal routes reuse staff dashboard auth assumptions
- do not store continuation secrets in plain query params after exchange completion
- keep continuation claims time-bounded
- keep continuation claims bound to the intended customer/ticket relationship
- prefer exchange of claim token for normal bearer token, then use standard authenticated APIs

## Recommended Portal Auth Direction

For Customer Portal Slice 1:

- keep backend bearer auth as the single authentication mechanism
- add customer-specific portal routes separate from `/dashboard`
- add a claim exchange endpoint that issues the normal access token for the linked customer user
- keep staff dashboard role rules unchanged
- keep customer portal role rules explicit and separate

## Bottom Line

The backend already supports customer authentication, but the frontend session and redirect model is currently staff-only. Customer Portal Slice 1 should extend the existing bearer-token system with a secure claim exchange and customer-specific route shell, not introduce a second authentication implementation.
