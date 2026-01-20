# Frontend Setup

This folder is a placeholder for your frontend application.

## Recommended: Lovable.dev Project

Clone your Lovable project directly into this folder:

```bash
# From project root
rm -rf frontend
git clone <your-lovable-repo-url> frontend
```

The `frontend/` folder is in `.gitignore`, so:
- The parent repo ignores it (no nested repo issues)
- The frontend has its own git tracking (Lovable can sync)
- Both repos evolve independently

## Working with Claude Code

Claude Code can read and edit files in `frontend/` from the parent folder, even though it's gitignored. This allows:
- Full-stack development from one working directory
- Coordinated changes across backend and frontend
- Changes tracked by the appropriate repo:
  - `backend/` changes → parent repo
  - `frontend/` changes → Lovable repo

## Committing Frontend Changes

Since frontend is a separate repo:

```bash
cd frontend
git add .
git commit -m "Your changes"
git push  # Syncs to Lovable
```

Or use Claude Code from the parent folder - it will handle the correct git context.
