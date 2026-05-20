# Structuring prompts for tool use

*Published 2026-01-22 on the Acme engineering blog*

The new tool-use API in v3 is powerful but easy to misuse. After watching dozens of customers stand up agent workflows, we've collected the patterns that consistently produce reliable agents — and the anti-patterns that don't.

## Start with the tool, not the prompt

The single most common mistake: treating tools as escape hatches inside an otherwise instruction-heavy prompt. "If the user asks about pricing, call `get_pricing`" embedded in a 600-token system prompt is fragile. The model has to decide, on every turn, whether the current input matches a fuzzy English description of when to call the tool.

Instead: design the tool's *name*, *description*, and *parameter schema* to make the call decision obvious. A tool called `get_pricing(plan: str)` with description "Returns the current price and feature list for a named plan" is self-describing. The system prompt only needs to say "use available tools when appropriate".

## Schema design: be specific, be terse

Two extremes both fail:

- **Too vague**: `params: { query: str }` forces the model to invent structure. You get tool calls with kitchen-sink queries.
- **Too verbose**: a 20-field schema where 19 fields are optional. The model fills in fields it shouldn't, hallucinates required values for optionals, or skips the tool entirely because the schema feels intimidating.

The sweet spot: required fields are required (no nullable required fields), optional fields are genuinely optional, and every field has a one-sentence description that includes a *typical example*.

## Multi-step plans

For agents that compose tool calls, we've had the best results with an *explicit planning* turn before any tool calls. Ask the model: "Given the user's request, list the steps you'd take using the available tools. Don't execute them yet." Then in a second turn, "Execute step 1."

This costs a round-trip but dramatically improves reliability for anything beyond two tool calls. Without it, models tend to "go shopping" — call tools they don't need to gather context they wouldn't have used.

## Error handling

When a tool call fails, return the *literal* error from the API in the tool result. Don't wrap it, don't reformat it, don't pre-interpret it. The model is usually better than your wrapper code at figuring out what to do next ("retry with corrected params" vs. "give up and tell the user"). Wrapping errors hides information that helps the model recover.

## Cite tools in the answer

Have the agent cite which tool it called and what the relevant output was, just like you'd cite a source in a RAG answer. This makes failures debuggable post-hoc and helps users trust the result.

## What we'd change if we started over

- We should have made tool *result* schemas first-class, not just tool *parameter* schemas. Models reason much better about typed outputs.
- We should have shipped a "dry run" mode where the agent emits the call it *would* make without executing. Customers built this themselves; we should have built it in.

If you're starting a new agent project on Acme today, the order we recommend: design the tools, then design the agent loop, then write the system prompt last. The prompt is the smallest part.
