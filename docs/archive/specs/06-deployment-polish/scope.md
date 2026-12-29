# Spec 06 — Deployment and Final Polish (scope outline)

Depends on Specs 04-05 and owner decisions D-S1 to D-S3. Expand when 05 is done.

- Cloudflare Pages deployment (`*.pages.dev`)
- Daily workflow: restore → ingest → transform → validate → export → publish → deploy.
  Schedules are enabled only with owner approval
- Failure notification (GitHub failed-run e-mail) and a freshness check
- Freshness indicator on the site
- Performance, mobile and accessibility testing; basic SEO; security review
- README, architecture and public methodology pages
- End-to-end tests

Not included: status page, extensive monitoring, custom domain, paid services.
