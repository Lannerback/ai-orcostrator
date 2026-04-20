# Project: Simple Notes API

## Goal

Create a simple REST API to manage notes.

The API should allow users to:
- create a note
- list all notes
- retrieve a note by id
- delete a note

## Technical Requirements

- Use Node.js with TypeScript
- Use Express.js as the web framework
- Use in-memory storage (no database)
- Use Bun as package manager

## Project Structure

The project should include:

- src/
  - index.ts (entry point)
  - routes/
    - notes.ts
  - services/
    - notesService.ts

## Functional Requirements

1. Create Note
   - Accept title and content
   - Generate a unique id

2. Get All Notes
   - Return list of notes

3. Get Note by ID
   - Return a single note
   - Return error if not found

4. Delete Note
   - Remove note by id

## Validation

- Ensure required fields are present when creating a note
- Return proper HTTP status codes

## Testing

- Add at least one test for:
  - creating a note
  - retrieving notes

## Constraints

- Do not use any external database
- Keep implementation simple
- Use TypeScript strict mode
