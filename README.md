# Madden tracker

A private franchise tracker on a Cloudflare Worker. The Madden Companion App sends its export to a private address on the site, and the site files it.

- `public/index.html` is the tracker. `public/host.js` handles sign-in, saving and incoming exports.
- `src/worker.js` is the server. Everything is stored in one SQLite Durable Object, which the free plan includes. None of it is in this repository.
- `npm install`, then `npm run dev` to run it locally or `npm run deploy` to publish. Pushing to `main` publishes too, once the repository is connected in Cloudflare.
