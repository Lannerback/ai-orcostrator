# Project: Enhanced Notes API

## Goal

Build a REST API to manage notes with additional capabilities for organization, validation, and basic observability.

The system must support:
- creating notes
- listing notes
- retrieving a note by id
- deleting a note
- updating a note
- filtering and searching notes

---

## Technical Requirements

- Use Node.js with TypeScript
- Use Express.js as the web framework
- Use in-memory storage (no external database)
- Use Bun as package manager
- Enable strict TypeScript configuration
- Organize code in a modular and scalable structure

---

## Project Structure

The project must include:

- src/
  - index.ts (entry point)
  - app.ts (Express app configuration)
  - routes/
    - notes.ts
  - services/
    - notesService.ts
  - models/
    - note.ts
  - middlewares/
    - validation.ts
    - errorHandler.ts
    - logging.ts
  - utils/
    - idGenerator.ts
    - responseFormatter.ts

- test/
  - notes.test.ts

---

## Functional Requirements

### 1. Create Note
- Accept title and content
- Generate a unique id
- Store creation timestamp
- Validate required fields

---

### 2. Get All Notes
- Return all notes
- Support optional filtering by title keyword
- Support optional sorting (by creation date)

---

### 3. Get Note by ID
- Return a single note by id
- Return appropriate error if not found

---

### 4. Update Note
- Allow updating title and/or content
- Update last modified timestamp
- Validate inputs

---

### 5. Delete Note
- Remove note by id
- Return appropriate response if not found

---

### 6. Search Notes
- Allow searching notes by partial title or content match

---

## Validation Requirements

- Validate request payloads for required fields
- Enforce consistent error responses
- Ensure all endpoints return appropriate HTTP status codes

---

## Middleware Requirements

- Request validation middleware
- Global error handling middleware
- Basic request logging middleware

---

## Testing Requirements

- Add tests for:
  - creating a note
  - retrieving notes
  - updating a note
  - deleting a note
- Ensure tests cover both success and failure scenarios

---

## Constraints

- No external database allowed
- Keep logic simple and readable
- Avoid over-engineering
- Maintain clear separation of concerns

---

## Expected Outcome

A working REST API with:
- clear project structure
- modular components
- validated inputs
- tested endpoints
- basic logging and error handling
