# Personalized templates (HarshilBhuva)

All 78 captured GitSkins templates, re-pointed to **your** GitHub data instead of
the antfu defaults. Every one:

- `username=HarshilBhuva` in all section-API URLs → renders **your** live stats/repos/badges
- avatar → `avatars.githubusercontent.com/u/170815086` (your numeric ID)
- hardcoded stat figures → your real numbers (6 repos · 819 contributions · 1 follower)
- identity text → "Harshil Bhuva / Cybersecurity Enthusiast"

Pick sections from any file(s) and paste into your profile README. The free
templates (`*-mine.md` without `-pro`) give the most complete code; the
`*-pro-mine.md` ones are Pro previews (some truncated at the source, so check
the tail).

## Suggested "bit of everything" mix
- `recruiter-ready-official-mine.md` — clean table layout, proof-at-a-glance grid
- `frontend-mine.md` / `devops-mine.md` — full section structure
- `signature-profile-mine.md` — the richest Pro source (badges, typing SVG, whoami)
- `everything-hub-mine.md` — dense, all sections

## DEFERRED IDEA — self-host the section images (do NOT build yet)

Right now every image in these files hotlinks the GitSkins API:

- **free** sections: `https://www.gitskins.com/api/section/{hero,stats,projects,stack,social,heatmap}?username=HarshilBhuva&theme=...&mode=...` → returns **clean SVG, no watermark**
- **Pro** sections: `https://www.gitskins.com/api/readme-reference/*` → SVG **with a "Pro preview / Unlock at gitskins.com" watermark** baked in

Idea (remember for later, not implemented): instead of hotlinking those URLs,
**copy / "take over" the images** so the profile README owns its own assets:

1. Grab each SVG via the browser **DevTools → Network** panel (filter `api/section`)
   or just `curl` the same URLs into `assets/` locally.
2. Rewrite every `<img src="https://www.gitskins.com/api/section/...">` to a
   local `assets/...` path.
3. Benefit: no external dependency (profile renders offline / survives GitSkins
   going away), no watermark on Pro, and the SVGs are static so they can be
   themed/recolored freely.

Caveat: the `username=HarshilBhuva` API SVGs are **live** (re-render with your
current stats), so a one-time curl freezes them at a snapshot — re-capture
periodically if you want them fresh. The free `api/section/*` ones are the ones
worth self-hosting; Pro ones are watermarked so self-hosting only helps the free set.
