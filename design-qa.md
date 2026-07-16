# Design QA — 系统运营健康

- Source visual truth: `stitch/stitch_compliance_watch_intelligence_system/internal_infrastructure_health/screen.png`
- Implementation screenshot: `reports/private/compliance-watch/operations-health-desktop.png`
- Responsive screenshot: `reports/private/compliance-watch/operations-health-390.png`
- Combined comparison: `reports/private/compliance-watch/operations-health-design-comparison.png`
- Viewport: desktop 1600 × 1280; responsive 390 × 844
- State: real local API response, `degraded / partial`, 3/4 connectors fully available, 8/12 structured sources API-verified, 10/10 backups protected, external writes disabled

**Findings**

- No actionable P0, P1, or P2 mismatch remains.
- Typography: the existing product Inter/system stack, weight hierarchy, line height, wrapping and compact labels are consistent with the source frame and the rest of Compliance Watch. Chinese product copy necessarily changes line lengths but does not clip.
- Spacing and layout: the source hierarchy is preserved as page header → primary status/metrics plus assurance rail → connection table. The implementation uses the existing 240px product sidebar and 64px top bar instead of the export's wider enterprise shell; this is an intentional product-system constraint, not isolated visual drift.
- Colors and tokens: navy shell, blue actions, amber degraded state, green safe boundaries, purple assurance bars, white panels and cool-gray table surfaces match the source intent through existing product tokens.
- Image quality and assets: the frame contains no custom raster imagery. All visible assets are standard interface icons, implemented with the product's existing icon family; there are no placeholder images, handcrafted SVGs, CSS drawings or substituted decorative assets.
- Copy and content: demo uptime, cloud instance, AI inference and database-connection numbers were replaced with real connector, structured-source, run, backup and side-effect evidence. The missing export action is intentional because no evidence-backed export endpoint exists.
- Interaction and accessibility: refresh succeeds, run and retention links are keyboard-reachable, focus styles come from the shared system, status is not color-only, headings/table semantics are present, reduced motion is respected, and the 390px connector table becomes labeled cards.
- Responsive: desktop and 390px both have zero page-level horizontal overflow; the mobile check found zero clipped page sections/cards.

**Open Questions**

- None for this slice. A future visual-only pass could reduce the density difference between the exported enterprise shell and the product's established shell, but changing the global navigation width for one screen would harm cross-route consistency.

**Implementation Checklist**

- [x] Reuse the selected Stitch frame and existing product design system.
- [x] Bind every visible metric to current local API evidence.
- [x] Remove unsupported export, uptime, AI throughput and cloud database claims.
- [x] Verify refresh and evidence-navigation interactions.
- [x] Verify desktop and 390px rendering, overflow and console state.

**Comparison History**

- Pass 1: source and desktop implementation were combined in one 3200 × 1328 comparison image. No P0/P1/P2 issue was found; no visual correction loop was required.
- Responsive pass: 390 × 844 implementation was captured after the lazy module finished loading. Page width remained bounded, all sections were visible, and no section/card reported clipping.

**Follow-up Polish**

- P3: consider a separate global-shell density study only if several future Stitch system-admin frames need the wider enterprise navigation treatment.

final result: passed
