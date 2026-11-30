# Authentication API

Purpose: document login and current-user endpoints.

Audience: frontend and backend engineers.

Related documents: [../architecture/authentication-and-rbac.md](../architecture/authentication-and-rbac.md).

| Method | Path | Auth | Roles | Purpose |
| --- | --- | --- | --- | --- |
| POST | `/auth/login` | Public | Any active user with valid credentials | Return JWT access token. |
| GET | `/auth/me` | Bearer | Authenticated users | Return current user. |
| GET | `/auth/permissions` | Bearer | Authenticated users | Return role permissions from `get_role_permissions`. |

`/auth/login` uses OAuth2 password form fields `username` and `password`. Frontend `src/app/login/page.tsx` stores the token, calls `/auth/me`, and routes by confirmed role.

Errors include `401` for invalid credentials/token and `403` for inactive login.
