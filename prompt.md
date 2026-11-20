Act as a senior software architect and technical lead.

Create a step-by-step development plan for a browser-based Jungle board game application built as WebAssembly, playable locally in any modern browser and deployable as a static site to a CDN such as Cloudflare Pages, with a GUI and a built-in AI so a human can play against the computer on a visual board.

Use the standard Jungle / Dou Shou Qi rules from this page as the main game specification and reference:
https://en.wikipedia.org/wiki/Jungle_(board_game)

If the board layout, terrain layout, or initial piece positions are unclear from the wiki page, also refer to:
https://veryspecial.us/free-downloads/AncientChess.com-DouShouQi.pdf

Do not restate the full rules in detail unless needed. Instead, refer to the source materials above and build the plan around implementing the ruleset correctly and consistently. If the sources mention ambiguous rules or variants, identify them, choose one clear standard interpretation, document it, and keep the implementation consistent.

Requirements:
- Choose the best programming language, architecture, web application framework (or no-framework approach), WebAssembly toolchain, and AI approach.
- All source code must be newly written for this application.
- Phase 1 must deliver a working browser GUI where a human can play against the AI, served locally with no build tooling required at runtime.
- The engine must be responsive and suitable for smooth local play.
- The app must be easy to build, run, test, and deploy locally.
- The final deliverable is a fully static site (no server-side code) that runs from a local file path or static host and can be deployed to Cloudflare Pages unchanged.
- Testing must be integrated throughout development.
- Automated tests must be created and maintained during development.
- Bugs found in testing or gameplay must be fixed and regression-tested until stable.
- The final application must complete full Jungle games correctly.
- AI-vs-AI mode is desirable if practical.
- Support choosing who moves first before a game starts, including human first or AI first.
- The whole UI must be beautiful.
- The game engine must play as strongly as possible.

Rule clarification for river jumping:
- Implement the lion and tiger river-jump behavior using this explicit interpretation.
- The lion is stronger than the tiger for river jumping.
- The lion can jump across the river both horizontally and vertically.
- Horizontal jump means jumping 4 rows across river.
- Vertical jump means jumping 3 cols across river.
- The tiger can jump only vertically 3 cols across river.
- Do not assume tiger has the same horizontal jump ability as lion unless the implementation explicitly supports it as an optional documented variant.
- Any rat-blocking behavior must still be handled correctly according to the selected ruleset.

UI requirements:
- The final UI must be polished and attractive, not just functional.
- The board should visually show river, trap, den, land, and other terrain clearly.
- Each piece should look like its animal, not just a letter or plain marker.
- Include good usability details such as piece selection highlights, legal move indicators, capture feedback, turn display, and win/loss messaging.
- Support flipping the board upside down as a view option. This feature must only rotate/flip the visual board orientation for display. It must not change the game state, must not swap sides internally, and must not change whose turn it is.
- Support a clear UI option to choose whether the human player or the AI moves first. This setting must affect only game start order and must work correctly together with the board-flip display option.
- Ensure the page renders well across different screen resolutions, window sizes, device pixel ratios, and common display aspect ratios, including laptops, tablets, and phones. The layout should scale cleanly without clipped controls, distorted board graphics, overlapping UI elements, or unreadable text.
- Avoid placeholder-style visuals in the final release except optionally in debug mode.
- The UI must work without any network access once the page is loaded: no CDN scripts, no remote fonts, no external images. All assets must be bundled or generated locally.
- The app should remain fully functional from a `file://` URL (no server required) and when served statically from Cloudflare Pages or any equivalent static host.

Release requirements:
- Produce a deployable static release in a release folder (the folder that would be uploaded to the static host).
- Include a Windows batch file at the repository root (for example `deploy-cloudflare.bat`) that deploys the WebAssembly application to the user's Cloudflare Pages account in one step: it must build the project (or support reusing an existing `release\` output), make sure Wrangler is available (fetch it on demand if necessary), authenticate with Cloudflare (opening a browser login if needed), and deploy the contents of `release\` to a Cloudflare Pages project — so the app can be published to a Cloudflare account page with a single command or double-click.
- The release folder must also include README.md with launch, gameplay, controls, notes, and a clear statement identifying which model and which code agent were used to complete the task.
- The release must be tested after building, not only during development.
- If release defects are found, fix, rebuild, and retest until the release passes.
- Save this prompt as prompt.md in the codebase.

Please provide:
- recommended tech stack and justification
- architecture and module breakdown
- phased roadmap
- test plan for each phase
- automated testing strategy
- AI/engine strategy
- performance optimization plan
- local build, run, and test workflow
- bug-fix and regression-test workflow
- packaging plan
- release validation plan
- expected release folder contents
- suggested README.md contents
- where prompt.md should be stored
- completion criteria

Completion is only achieved when the game is playable and stable in a browser, completes full games correctly, passes required automated tests, produces a tested static release folder deployable to Cloudflare Pages (or equivalent), includes README.md with the model/code-agent statement, includes prompt.md in the codebase, and renders correctly across different screen resolutions and pixel densities.

Reference implementation note: a working WebAssembly + Web platform implementation of this prompt lives in the `web/` directory of this repository (Rust engine in `web/engine`, frontend in `web/`, build output copied into `release/` by `npm run build`). Treat it as a reference for the architecture and as a source of truth for how the rules are interpreted in code, but do not assume it is beyond improvement.
