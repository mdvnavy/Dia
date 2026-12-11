# Dia Creative workspace

Status: draft proposal. No application behavior, provider configuration, or deployment changes in this PR.

## Goal

Give independent creators and small teams a workspace to develop and refine visuals for campaigns and product launches. Build on Dia's intake-to-output workflow rather than making a generic chat tool or replacing consultant Discovery.

## First workflow

1. Open **Creative** alongside **Discovery**. Discovery remains the default and existing intakes, documents, and client memory stay unchanged.
2. Start a campaign brief: product, audience, goal, channels, tone, and constraints. Add one or two product photos the user is authorized to use.
3. Draft two distinct creative directions with a hook, frame-by-frame shot list, and caption options. Edit the brief or a single output without losing the approved photos or other drafts.
4. Optionally turn an approved still into a short promo clip. Compare the result with the original before keeping it. Check garment colour, artwork, logos, legible text, and proportions. If the clip drifts, reject it; the original photos, shot list, and copy are still usable.
5. Export a campaign pack: brief, selected direction, shot list, captions, and links to reviewed assets. No automatic social posting.

## One workspace, three pieces

- **Canvas:** one focused, Paper-inspired editing surface. Put the campaign board in the centre; show controls only for the selected item. Keep the brief and approved references within reach, instead of adding a dashboard full of cards or decorative borders. Preserve visible keyboard focus.
- **Palette and visual board:** bring over the useful colour-workbench behaviours first: extract colours from a photo, adjust and save a palette, check text contrast, and export the board. Keep the palette with the project and use it across directions and exports. Do not bring over the standalone app shell or whole catalogue by default.
- **Quick actions:** use the desktop companion only as an interaction reference. Put actions like Add reference, Extract palette, and Export board in an in-app command menu. Do not port the floating Windows helper, tray, or local actions.

**Recommended first slice:** one campaign project with a brief, approved reference photos, an editable palette and storyboard, and one export. A practical visual test: add a sample photo, extract and adjust its palette, try two storyboards, export the selected one, then switch back to Discovery without losing either mode's work. Add optional video generation in a second slice, after the editing flow works without a provider.

## Proposed build

- **Recommended: a separate mode in Dia.** Reuse sign-in and editor patterns from the existing workspace; give creative projects their own data and usage boundaries. The first release does not need a shared client/creative schema.
- **Alternative: an independent app.** Cleaner isolation but duplicates the shell and creates a second place to sign in and manage work. Revisit only if the workflows diverge materially.
- **Avoid: another tab in a Discovery intake.** It would make qualification, scoring, and client-memory assumptions leak into creative projects.

Start with editable briefs and exportable concepts using fictional fixtures and a stub for generation. Keep provider calls behind an interface and a feature flag. Trial an image-to-video provider with authorized sample assets only after checking data handling and cost limits. An unavailable provider must not block the brief, captions, or photo-based workflow. No change to Gemini or the deterministic Discovery pipeline.

## First review

- Is a short promo made from product stills the right first workflow, or should the first release stop at the editable brief and storyboard?
- Verify a user can switch modes without losing work and that Creative never writes to Discovery client memory.
- Before enabling paid generation, verify explicit per-run approval, a spend ceiling, asset deletion, and a clear failed-job state.
- Review side-by-side with the original product photos on mobile and desktop before anything is called ready to publish.

Out of scope: replacing Discovery, automatic publishing, building a full video editor, or committing to a specific model vendor.
