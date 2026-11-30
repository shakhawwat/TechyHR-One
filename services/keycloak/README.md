# Local Keycloak development provider

This service is development-only and is published exclusively on
`127.0.0.1:8180`. Its embedded development database is isolated in the
`techyhr_keycloak_data` Docker volume.

The private `.env` contains generated bootstrap credentials and must remain mode
`600`. Do not copy it into documentation, shell history, or application logs.
The bootstrap account manages the local identity provider; it is not a TechyHR
tenant administrator identity.

The `techyhr-dev` realm uses a public `techyhr-local-admin` client with
Authorization Code flow, S256 PKCE, and a loopback callback. Direct access grants
(password grant), implicit flow, and service accounts are disabled. The realm's
Configure OTP required action is a default action, so an operator-created user
must enroll TOTP during first sign-in and use it on subsequent browser sign-ins.
