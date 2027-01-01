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

Sign-ups go to Netlify Forms (Netlify → Forms → waitlist). Visits are
counted by Umami Cloud, cookieless, once `NEXT_PUBLIC_UMAMI_ID` (the
website ID from Umami) is set in Netlify's environment variables; the
funnel shows there as the events `form_start`, `waitlist_joined` and
`waitlist_error`. Browsers sending Global Privacy Control or Do Not Track
aren't counted.
