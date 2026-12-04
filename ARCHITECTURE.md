# Architecture
- Python standard-library HTTP server exposes JSON API and serves static frontend.
- SQLite schema is initialized idempotently on startup.
- Passwords use PBKDF2-HMAC-SHA256; session tokens are HMAC-signed and stored in HttpOnly/SameSite cookies.
- The browser editor runs user HTML in a sandboxed iframe; no server-side arbitrary code execution.
- Track/lesson seed content is intentionally foundational and limited; it is not a substitute for the full curriculum.
