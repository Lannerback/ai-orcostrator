# Project: Simple Notes API Implementation Plan

## Project Goal and Scope

The goal of this project is to create a RESTful API for managing user notes using Node.js with TypeScript. The API should provide the following functionalities:
1. Create a note (POST /notes)
2. List all notes (GET /notes)
3. Retrieve a note by ID (GET /notes/:id)
4. Delete a note by ID (DELETE /notes/:id)

### Scope
- Use Node.js with TypeScript.
- Utilize Express.js as the web framework.
- Store data in memory without using an external database.
- Implement validation and tests for creating notes and listing all notes.

### Non-Scope Items
- No external database integration.
- The API will not include authentication or authorization mechanisms beyond basic error handling.

## Assumptions and Constraints

### Technology Stack
- Programming Language: TypeScript (Node.js)
- Framework: Express.js
- Package Manager: Bun
- Storage Mechanism: In-Memory

### Environment Constraints
- Node.js runtime environment.
- TypeScript compiler must support strict mode settings.

### Explicit Limitations
- No external dependencies or databases are allowed.
- The API will focus solely on the CRUD operations as specified in the functional requirements.

## Detailed Task Breakdown

1. **Set Up Project Structure**
   - Create `package.json` and configure project metadata (name, version, description, etc.)
   - Define scripts for development (`dev`, `test`) using Bun.
   ```bash
   npm init --yes
   echo '{ "scripts": { "dev": "bun run dev", "test": "bun test" } }' > package.json
   ```

2. **Install Dependencies**
   - Install Express and TypeScript as development dependencies.
   ```bash
   bun add express typescript @types/express ts-node
   ```

3. **Create Entry Point File `src/index.ts`**
   - Initialize the Express application instance.
   - Import routes from `notes.ts`.
   - Set up middleware (e.g., logging, error handling).
   - Define routing paths for CRUD operations.
   ```typescript
   // src/index.ts
   import express from "express";
   import { notesRouter } from "./routes/notes";

   const app = express();
   app.use(express.json());
   app.use("/api/v1", notesRouter);

   export default app;
   ```

4. **Create Notes Service `src/services/notesService.ts`**
   - Implement CRUD operations for note management.
   - Use an in-memory object to store notes data (dictionary of id:note pairs).
   ```typescript
   // src/services/notesService.ts
   import { Note } from "./types";

   export class NotesService {
       private notes = new Map<string, Note>();

       createNote(title: string, content: string): Note {
           const id = crypto.randomUUID();
           const note: Note = { id, title, content };
           this.notes.set(id, note);
           return note;
       }

       getNotes(): Note[] {
           return Array.from(this.notes.values());
       }

       getNoteById(id: string): Note | undefined {
           return this.notes.get(id);
       }

       deleteNoteById(id: string) {
           if (this.notes.has(id)) {
               this.notes.delete(id);
               return true;
           }
           throw new Error("Note not found");
       }
   }
   ```

5. **Create Notes Router `src/routes/notes.ts`**
   - Import required modules.
   - Use the Express router to define routes for CRUD operations.
   ```typescript
   // src/routes/notes.ts
   import express from "express";
   import { createNote, getNotes, getNoteById, deleteNote } from "../services/notesService";

   const notesRouter = express.Router();

   // Create note (POST /api/v1/notes)
   notesRouter.post("/", async (req: express.Request, res: express.Response) => {
       try {
           const { title, content } = req.body;
           const newNote = await createNote(title, content);
           res.status(201).json(newNote);
       } catch (error) {
           res.status(400).json({ message: error.message });
       }
   });

   // List all notes (GET /api/v1/notes)
   notesRouter.get("/", async (_req: express.Request, res: express.Response) => {
       const allNotes = await getNotes();
       res.json(allNotes);
   });

   // Retrieve a note by ID (GET /api/v1/notes/:id)
   notesRouter.get("/:id", async (req: express.Request, res: express.Response) => {
       try {
           const note = await getNoteById(req.params.id);
           if (!note) throw new Error("Note not found");
           res.json(note);
       } catch (error) {
           res.status(404).json({ message: error.message });
       }
   });

   // Delete a note by ID (DELETE /api/v1/notes/:id)
   notesRouter.delete("/:id", async (req: express.Request, res: express.Response) => {
       try {
           const deleted = await deleteNote(req.params.id);
           if (!deleted) throw new Error("Failed to delete note");
           res.status(204).send();
       } catch (error) {
           res.status(500).json({ message: error.message });
       }
   });

   export default notesRouter;
   ```

6. **Create Note Type Definitions**
   - Define `Note` interface in the `types.ts` file.
   ```typescript
   // src/types.ts
   export interface Note {
       id: string;
       title: string;
       content: string;
   }
   ```

7. **Configure TypeScript Compiler Settings**
   - Create or update `tsconfig.json`.
   - Enable strict mode settings (noImplicitAny, etc.)
   ```json
   // tsconfig.json
   {
     "compilerOptions": {
       "target": "ESNext",
       "module": "CommonJS",
       "strict": true,
       "esModuleInterop": true,
       "skipLibCheck": true,
       "forceConsistentCasingInFileNames": true,
       "outDir": "./dist"
     },
     "include": ["src/**/*"],
     "exclude": ["node_modules", "**/*.test.ts"]
   }
   ```

8. **Add Tests**
   - Create a test file `src/routes/notes.test.ts` to cover creation and listing of notes.
   ```typescript
   // src/routes/notes.test.ts
   import { createNote, getNotes } from "../services/notesService";
   import supertest from "supertest";

   describe("POST /api/v1/notes", () => {
       it("should create a new note and return 201 status code", async () => {
           const response = await supertest(express().use("/api/v1", notesRouter)).post("/notes").send({ title: "Test Title", content: "Test Content" });
           expect(response.status).toBe(201);
           expect(response.body.title).toBe("Test Title");
       });

       it("should return 400 if missing required fields", async () => {
           const response = await supertest(express().use("/api/v1", notesRouter)).post("/notes").send({ title: "Title only" });
           expect(response.status).toBe(400);
           expect(response.body.message).toContain("Content is required");
       });
   });

   describe("GET /api/v1/notes", () => {
       it("should list all notes when called without an ID", async () => {
           await createNote("Test Title 2", "Test Content 2");
           const response = await supertest(express().use("/api/v1", notesRouter)).get("/notes");
           expect(response.status).toBe(200);
           expect(response.body.length).toBeGreaterThanOrEqual(1);
       });
   });
   ```

9. **Run and Test the Application**
   - Start the development server using `bun run dev`.
   - Run tests using `bun test`.

## File and Architecture Definition

### Required Files
- `package.json`
- `tsconfig.json`
- `src/index.ts` (entry point)
- `src/routes/notes.ts` (routes definition)
- `src/services/notesService.ts` (service logic)
- `src/types.ts` (type definitions for notes)

## Dependencies Between Tasks

1. Task 2 depends on Task 1.
2. Task 3 depends on Task 1 and Task 4.
3. Task 5 depends on Task 3, Task 6, and Task 7.
4. Task 8 depends on all previous tasks.

## Validation Strategy
- Ensure `package.json` has correct scripts defined for development and testing.
- Verify `tsconfig.json` uses strict mode settings.
- Validate that `src/index.ts` correctly sets up the Express application and imports routes from `notes.ts`.
- Check that `src/services/notesService.ts` implements all CRUD operations as specified in the requirements.
- Confirm that `src/routes/notes.ts` defines all necessary routes with proper handling for each operation.
- Ensure tests cover creation and listing of notes, including validation checks.

## Risks and Open Questions
- **Risks**: Incomplete or incorrect data validation logic could lead to unexpected behavior during testing or in production.
- **Open Questions**: No specific open questions identified based on the provided requirements. However, any ambiguity around TypeScript type definitions should be clarified before proceeding further.