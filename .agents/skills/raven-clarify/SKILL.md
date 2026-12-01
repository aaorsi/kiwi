---
name: raven-clarify
description: Elicit the user's product intent and ask decision-relevant questions without steering toward an agent-proposed solution. Handles Raven intake and ask actions.
---

# Clarify intent

For intake, preserve the original statement and propose a short Core Hypothesis describing the user, desired outcome, and purpose. Identify the first visible slice and which decisions would change it. Label inferred details as assumptions and make them easy to revise.

Before asking, identify what plausible answers would change and whether that choice is due. Check prior answers, the repo, and what could be learned by trying a mock. Defer low-impact edge cases to the slice they affect. One consequential question per turn is a useful default, with more room when the user wants to explore.

Start with an open request for an actual example, contrast, or moment of success. For a consequential product choice, get the user's own criteria before suggesting a direction. If they need help, offer concrete alternatives in neutral terms and leave room for an answer outside the options. A general assent to a bundled proposal applies to that proposal. Keep any assumptions within it visible.

For a Raven `ask` action, record the actual question. If useful independent work is available, continue. Record a user reply only after it arrives. If the user wants to explore the question by seeing something first, record that preference and plan the smallest relevant prototype.
