# ADR 0001: Use React and Vite for the frontend

- **Status:** Accepted
- **Date:** 2026-12-15

## Context

The project started with a Vaadin frontend, but that framework is not a good fit
for the way this project should be built and maintained. The backend is already
a Spring Boot HTTP API, and the frontend should be a separate JavaScript
application that calls that API.

## Decision

Replace the Vaadin frontend with a React single-page application built and
served during development by Vite. Keep Spring Boot as the backend and keep the
frontend and backend as separate applications. Vite proxies `/api` requests to
the backend during local development.

Vaadin is not the frontend framework for this project. New frontend work belongs
in the React application; do not reintroduce Vaadin dependencies, components,
or a Vaadin Maven module.

## Consequences

- Frontend development uses JavaScript, React, npm, and Vite.
- The frontend no longer requires Java or Maven to run.
- Backend API contracts remain independent of frontend rendering.
- Local development requires the backend and Vite dev server to run separately.
- Maven builds verify the backend; `npm run build` verifies the frontend.
