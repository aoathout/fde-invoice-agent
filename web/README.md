# Review UI shell

Next.js status page for the invoice intake agent. The queue, the invoice image, and approve / edit / reject are later milestones.

From the repo root:

```bash
cd web
npm ci
npm run dev
```

Open http://127.0.0.1:3000. The API is separate: `uv run invoice-agent` on http://127.0.0.1:8000.

`npm run lint` and `npm run build` are what CI runs. The production build is the TypeScript check for this app. See the root [README](../README.md).
