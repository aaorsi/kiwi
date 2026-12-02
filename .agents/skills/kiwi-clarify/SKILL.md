---
name: kiwi-clarify
description: Elicit product context without steering the user, then frame the Key Decisions and Knowledge Gaps that guide Kiwi's design challenge.
---

# Clarify intent

## Intake

Begin with several open, neutral questions. Ask about the user, their current workflow, the outcome they want, and what would count as success. Use the original message, available codebase context, and earlier answers to choose the questions. Group related questions in a short batch. Ask focused follow-ups when the answers leave an important part of the idea unclear.

Keep recommendations, comparisons of proposed solutions, and artifacts for later actions. During intake, give the user room to describe the problem in their own terms. Reflect it plainly after the answers. When the context is sufficient, record a short Core Hypothesis and label inferred details as assumptions.

An intake reply returns to the intake action. Use the `questions` result and `stage-answer` input to retain the full exchange.

## Frame learning

Before challenging the design, identify the Key Decisions that could change the direction. Give each a point by which it matters and a linked Knowledge Gap. List more than one when the context surfaces distinct uncertainties. Choose the smallest appropriate learning method for each gap. Use research for precedent and facts, user input for preferences, a mockup for feedback on the intended experience, and an experiment for feasibility.

Record the agenda using the `frame-learning` action. Leave edge cases and reversible details for the delivery phase where they matter. Record a gap as open when you still need evidence.

## Later learning questions

For a Kiwi `ask` action, explain why the specific answer is needed and record the actual question. Continue independent work where possible. If the user would learn more by trying something, record that observation and route it through the appropriate planned prototype or an explicit Kiwi review.
