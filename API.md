# API summary
- `GET /api/health`, `GET /api/tracks`, `GET /api/tracks/{slug}`, `GET /api/posts`
- `POST /api/register` `{name,email,password}`, `POST /api/login` `{email,password}`, `POST /api/logout`
- Authenticated: `GET /api/me`, `POST /api/progress/{lesson_id}`, `GET|POST /api/projects`, `DELETE /api/projects/{id}`, `POST /api/posts`
- Quiz: `POST /api/quiz/{quiz_id}` `{choice}` (answer feedback only; quiz listing UI is not yet implemented)
All API bodies are JSON. Authentication uses a signed HttpOnly cookie.
