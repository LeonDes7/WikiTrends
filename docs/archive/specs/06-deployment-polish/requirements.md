# Requirements

1. Restore all API history and slug state for a full rebuild. Run daily ingestion, transform, validation and export before publishing a release snapshot. Reject failed or incomplete runs without replacing the previous export.
2. Explain provenance, methodology and licensing. Supply a recovery page, canonical metadata, favicon, robots, sitemap and static security and cache headers.
3. Exercise the synthetic site at desktop and mobile sizes in Chromium with the deployed CSP, local request checks and WCAG A/AA scans.
4. Keep live actions manual. Require explicit opt-in for deployment and owner review before scheduling, live ingestion and launch.
