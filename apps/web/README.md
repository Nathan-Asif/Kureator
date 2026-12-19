# Kureator Web (`apps/web`)

Next.js (App Router) + TypeScript frontend for Kureator, run natively via Node.js.

## Entry Points & Structure

- `src/app/layout.tsx` & `src/app/page.tsx` — Branded dark-first Kureator application shell
- `src/app/globals.css` — Official coral-to-rose (`#FF704F` → `#F94B6C` → `#E91E73`) theme tokens
- `src/lib/api-client.ts` — Centralized API client reading `NEXT_PUBLIC_API_BASE_URL`
- `src/modules/` — Feature module boundaries (`auth`, `workspaces`, `media`, `highlights`, `clips`, `kuro`, `analytics`, `integrations`)
- `public/assets/imgs/` — Official Kureator logo assets

## Native Setup (Manual)

```powershell
cd apps/web
npm install
copy .env.example .env.local
npm run dev
```
