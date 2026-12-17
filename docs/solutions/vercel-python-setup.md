# Vercel surprises with a Python app

**Date**: 2026-12-16

## The problem
- Creating a Blob store from the command line (CLI 68.7) added `BLOB_READ_WRITE_TOKEN`, not the
  `BLOB_STORE_ID` the docs describe. A "skip saving if there's no store" check on `BLOB_STORE_ID` would
  have skipped every save in production, silently, with all tests passing.
- The first deploy served `app.py` and other source files to the public and gave 404 for `/recipe`.

## The solution / decision
- `recipe/saved.py` checks `BLOB_READ_WRITE_TOKEN`. The Blob package accepts either one.
- `vercel.json` sets `"framework": "fastapi"`, so everything goes through the app.

## Why it wasn't obvious
Tests fake the storage, so only a live send shows whether saving works. After any storage or deploy
change, send one recipe, open it from the list, and check that `/app.py` gives 404.

## Pointers
- `vercel env ls production`
- `vercel env run -e production -- <command>` runs code here against the real store without writing
  the token to disk
- https://vercel.com/docs/vercel-blob/python-sdk-reference
