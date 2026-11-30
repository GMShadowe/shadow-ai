# shadow-web

Shadow's landing page. Next.js (App Router), Tailwind 4, shadcn/ui, three.js
via @react-three/fiber, and GSAP.

Colours, type and voice follow [`../DESIGN.md`](../DESIGN.md), on its Cream
theme. Fonts are self-hosted in `src/app/fonts/`.

```bash
npm install
npm run dev     # http://localhost:3000
npm run build   # the page is fully prerendered
```

The page fits one screen; every animation is CSS and respects reduced motion.

Sign-ups and visit counts go to our own server through `collector/` (see its
README) once `NEXT_PUBLIC_COLLECT_URL` is set at build time; until then the
form posts to Netlify Forms and nothing is counted.
