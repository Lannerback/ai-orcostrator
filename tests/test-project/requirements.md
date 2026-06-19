# Node.js/TypeScript User API - Requirements Document

## Overview
A REST API built with Node.js, Express, and TypeScript that provides CRUD operations for user management. The API reads user data from a sample JSON file (50 example users) and supports authenticated administrative operations. The system implements a layered architecture (Controller/Service/DAO) for maintainability and clear separation of concerns.

## Functional Requirements

**R1:** Implement `GET /users` endpoint to retrieve all users with pagination support (page number and limit query parameters).

**R2:** Implement filtering capability on `GET /users` endpoint to filter users by email address via query parameter.

**R3:** Implement `GET /users/:id` endpoint to retrieve a single user by ID. Return 404 if user does not exist.

**R4:** Implement `POST /users` endpoint to create a new user. This endpoint requires authentication. Accept id, name, email, and age as request body fields.

**R5:** Implement `PUT /users/:id` endpoint to update an existing user by ID. This endpoint requires authentication. Return 404 if user does not exist.

**R6:** Implement `DELETE /users/:id` endpoint to delete a user by ID. This endpoint requires authentication. Return 404 if user does not exist.

**R7:** Implement an authentication module that validates requests using credentials stored in `auth.json` (email and cleartext password). Authenticated requests must include valid credentials in the Authorization header or request body.

**R8:** Create `users.json` sample data file containing exactly 50 example users with fields: id (unique), name, email, age.

**R9:** Create `auth.json` sample data file containing a list of email/password pairs. Each user in `users.json` must have a corresponding entry in `auth.json`.

**R10:** Implement global error handling that returns appropriate HTTP status codes and error messages (e.g., 404 for not found, 401 for unauthorized, 400 for bad request, 500 for server errors).

**R11:** Structure the codebase using layered architecture: Controller layer (HTTP handling), Service layer (business logic), and DAO layer (data access).

## Non-Functional Requirements & Constraints

- **Language & Runtime:** Node.js with TypeScript (strict type checking, no `any` types).
- **Framework:** Express.js for HTTP server and routing.
- **Architecture:** Three-layer architecture (Controller → Service → DAO).
- **Data Storage:** File-based storage using JSON files (`users.json` and `auth.json`).
- **Authentication:** Simple credential-based authentication (cleartext passwords for demo purposes only).
- **Error Handling:** Structured error responses with appropriate HTTP status codes and error messages.
- **Code Quality:** No God files—split logic across multiple classes following Single Responsibility Principle. Each module handles a single concern.
- **Type Safety:** Full TypeScript typing; avoid `any` types.

## Scope & Out of Scope

### In Scope
- CRUD operations on user data from JSON file
- Pagination support for user listing
- Email-based filtering
- Simple credential-based authentication
- Error handling for missing users and invalid requests
- Sample data with 50 users

### Out of Scope
- Database persistence (PostgreSQL, MongoDB, etc.)
- User registration or password change endpoints
- JWT or OAuth authentication mechanisms
- Rate limiting or API key management
- Logging to external systems
- Frontend or UI components
- Email validation or verification
- User roles or authorization levels beyond authenticated/unauthenticated

## Acceptance Criteria

- [ ] `GET /users` returns paginated user list; pagination parameters (page, limit) work correctly.
- [ ] `GET /users?email=<value>` filters users by email address.
- [ ] `GET /users/:id` returns the user with matching ID or 404 if not found.
- [ ] `POST /users` requires authentication; creates new user and returns 201; unauthenticated requests return 401.
- [ ] `PUT /users/:id` requires authentication; updates existing user or returns 404; unauthenticated requests return 401.
- [ ] `DELETE /users/:id` requires authentication; deletes user or returns 404; unauthenticated requests return 401.
- [ ] `users.json` contains exactly 50 sample users with id, name, email, age fields.
- [ ] `auth.json` contains email/password pairs for all users in `users.json`.
- [ ] Authentication validation correctly matches credentials against `auth.json`.
- [ ] All error responses include appropriate HTTP status codes and descriptive error messages.
- [ ] Codebase follows three-layer architecture with Controller, Service, and DAO layers in separate modules.
- [ ] All TypeScript code is strictly typed with no `any` types.
- [ ] Unit tests exist for Service and DAO layers.

## Open Assumptions

- **Cleartext Passwords:** Passwords are stored in plaintext in `auth.json`. This is a known security risk accepted for demonstration purposes only.
- **Authentication Method:** Authentication is implemented as simple credential passing (not JWT or OAuth).
- **No Persistence:** User modifications (POST, PUT, DELETE) affect the in-memory representation only; the original `users.json` file is not modified.
- **Sample Data Sufficiency:** 50 sample users is adequate for demonstration and testing.
- **Express Framework:** Express.js is the chosen web framework.
- **No Database Layer:** Data is read from and managed through JSON files without an ORM or database abstraction layer.
- **Synchronous File I/O:** File I/O operations may use synchronous or asynchronous patterns as appropriate for the demo scope.