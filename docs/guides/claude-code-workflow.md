# Claude Code Workflow Guide

How to run the extraction phase of the regulatory-archaeology toolkit using Claude Code.

## Who this is for

You have a Claude Code Max subscription (the 20x plan works, but be aware of rate limits). You have the toolkit cloned and its dependencies installed. You are comfortable in a terminal.

Prerequisites:

- **Python 3.11+** with the toolkit's dependencies installed (`uv sync` or `pip install -e .`)
- **pandoc** installed and on your PATH (the download phase needs it; extraction does not, but your pipeline will)
- **Claude Code CLI** installed and authenticated (`claude --version` should return something)

If any of those are missing, run `python tools/doctor.py` first. It checks everything and tells you what to fix.

## The pattern

The extraction workflow is per-statute, single-shot. You feed a statute's markdown into Claude alongside the extraction prompt, constrained by a JSON schema. You get back a schema-valid JSON extraction. One statute per invocation, one invocation per session. Repeat for every statute in your corpus. There is no multi-statute batch mode and no persistent conversation state between extractions.

## The command

Here is the canonical extraction command. Copy it, replace `STATUTE_ID` with your act identifier (e.g. `C2004A03712` for the Privacy Act), and run it:

```bash
claude -p \
  --bare \
  --no-session-persistence \
  --json-schema prompts/schemas/extraction.schema.json \
  --model opus \
  --max-turns 3 \
  < output/text/STATUTE_ID.md \
  > output/extractions/STATUTE_ID.json
```

Make sure `output/text/STATUTE_ID.md` exists (the download phase produces these) and that `output/extractions/` exists as a directory. The command reads the statute markdown from stdin, applies the extraction prompt and schema, and writes the structured JSON to stdout.

The extraction prompt at `prompts/extract_provisions.md` is bundled into the schema invocation automatically by Claude Code when you use `--json-schema`. The prompt tells the model what to extract. The schema guarantees the output shape.

## Why each flag matters

### `-p` (print mode)

Runs Claude Code in non-interactive print mode. No TUI, no conversation interface. Stdin goes in, stdout comes out. This is what makes the command scriptable.

### `--bare`

Skips auto-discovery of hooks, skills, MCP servers, and `CLAUDE.md` files. Without this flag, Claude Code walks up your directory tree looking for project configuration, loads any MCP servers it finds, and initializes the full agent runtime. None of that is useful for a stateless extraction call. `--bare` makes startup fast and deterministic.

### `--no-session-persistence`

By default, Claude Code writes session files to `~/.claude/` so you can resume conversations later. For extraction, each statute is a one-shot call with no follow-up. Without this flag, you accumulate hundreds of dead session files (one per statute) that serve no purpose. This keeps your session directory clean.

### `--json-schema`

This is the important one. Points Claude Code at `prompts/schemas/extraction.schema.json` and activates structured outputs. The model's output is constrained at the grammar level to be valid against your schema. This is not "ask nicely and hope" -- it is guaranteed compliance. If the schema says a field is required, it will be present. If it says a value must be one of an enum, it will be.

Structured outputs shipped as a beta in November 2025. The key detail: when using `--json-schema`, the extraction result lands in `.structured_output` on the response object, NOT in `.result`. This catches people. If you are parsing the JSON output programmatically and getting nulls, check that you are reading the right field.

Reference: [Structured Outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)

### `--max-turns 3`

Caps the number of agent turns at 3. For extraction, the model should produce the JSON in a single turn. Setting a cap prevents runaway agent loops where the model decides to use tools, encounters errors, and retries indefinitely. Three turns gives enough room for the model to self-correct once if needed, without letting a bad run burn through your rate limit.

### `--model opus`

Pins the model to Opus. Extraction quality depends heavily on the model's ability to read dense legal text and make judgment calls about AI relevance. Opus is the right tool here. Pinning the model also means your extractions are reproducible -- you will not get different results because Claude Code silently upgraded to a newer default.

## Cost and rate-limit realities

Claude Code Max subscriptions come with usage limits. On the 20x plan, the current limits are approximately:

- ~900 messages per 5-hour rolling window
- ~220,000 tokens per 5-hour rolling window

There are reports of tighter enforcement since Claude Code v2.1.89. The limits may feel lower than the numbers suggest, particularly for heavy extraction workloads. See [anthropics/claude-code#41788](https://github.com/anthropics/claude-code/issues/41788) for community discussion.

### Cache dynamics

Anthropic's prompt caching has a 5-minute TTL. In theory, if you run multiple extractions within a 5-minute window, the prompt and schema get cached and subsequent calls are cheaper (in token-budget terms). In practice, this was more useful before March 2026, when the cache TTL was quietly reverted to 5 minutes from a longer window. See [anthropics/claude-code#46829](https://github.com/anthropics/claude-code/issues/46829) for the regression.

Per-statute single-shot extraction means each call sends unique statute content. The only cacheable portion is the prompt and schema prefix. Whether that hits the minimum 1,024-token threshold for caching depends on your prompt size.

Reference: [Prompt Caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)

### Batching recommendation

If you have multiple statutes to extract, queue 3 to 5 small ones within a 5-minute window. This maximizes your chance of reusing the cached prompt and schema across calls. For larger statutes that consume most of your token budget in a single call, there is no batching benefit -- just run them one at a time and pace yourself against the rate-limit window.

No dollar estimates in this guide. Cost depends on your plan, your usage patterns, and how many statutes you are extracting. The economics are real but variable.

## Resumption after a crash

If your extraction run gets interrupted (rate limit, terminal crash, network drop), here is how to pick up where you left off:

1. List what is already in `output/extractions/`:
   ```bash
   ls output/extractions/
   ```

2. For each file that exists, check whether it is valid JSON and conforms to the schema:
   ```bash
   python -c "
   import json, sys
   try:
       data = json.load(open(sys.argv[1]))
       # Check for required top-level fields
       required = ['act_id', 'act_name', 'provisions', '_meta']
       missing = [f for f in required if f not in data]
       if missing:
           print(f'INVALID: missing {missing}')
           sys.exit(1)
       print('OK')
   except json.JSONDecodeError:
       print('INVALID: not valid JSON')
       sys.exit(1)
   " output/extractions/STATUTE_ID.json
   ```

3. If a file exists but is invalid JSON (partial write from a crash), delete it and re-extract:
   ```bash
   rm output/extractions/STATUTE_ID.json
   # Then re-run the extraction command above
   ```

4. Skip any statute that already has a valid extraction file. Only re-run the ones that are missing or invalid.

The pipeline scripts in `tools/` handle their own checkpointing (particularly `02_fetch_full_corpus.py`), but the extraction phase is your responsibility to manage. The pattern is simple: check, skip, or re-extract.

## API-key alternative

If you prefer to use the Anthropic API directly instead of Claude Code, the same prompt and schema work with the Anthropic Python SDK. You would load `prompts/extract_provisions.md` as your system prompt, pass the statute markdown as user content, and use the structured outputs feature to constrain the response to `prompts/schemas/extraction.schema.json`.

The economics are different: API usage is pay-per-token rather than subscription-based. For a large corpus, the API may be cheaper or more expensive depending on your Claude Code plan and how hard you hit the rate limits. The API also has its own rate limits, but they are per-key rather than per-account, and you can request increases.

See [Anthropic Structured Outputs (API)](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) for the API-side implementation. This guide does not cover the API workflow in detail. Claude Code is the primary path.

## Troubleshooting

### Schema validation errors

**Symptom:** You parse the output JSON and get nulls or empty objects where you expected data.

**Cause:** When using `--json-schema`, the extraction result is in `.structured_output` on the response, not `.result`. This is the most common mistake. If you are scripting around the output and reading `.result`, you will get nothing.

**Fix:** Read from `.structured_output`. If you are piping stdout to a file (as the canonical command does), the file should contain the JSON directly. If it does not, check that your Claude Code version supports `--json-schema` (it shipped in the November 2025 beta).

### Rate limit 429

**Symptom:** Claude Code returns a 429 error or prints a rate-limit message.

**Cause:** You have exceeded your plan's token or message budget for the current 5-hour rolling window.

**Fix:** Wait for the window to reset. The 5-hour window is rolling, so the oldest messages in your window will expire continuously. You do not need to wait the full 5 hours. Batch smaller statutes together in future runs to make better use of each window. If you are consistently hitting limits, consider spacing extractions across multiple sessions throughout the day.

### Timeout on large statutes

**Symptom:** The extraction hangs or times out on a particularly large statute.

**Cause:** Some statutes are very large. The Corporations Act, for example, is 4,826 pages. If the converted markdown exceeds roughly 200,000 tokens, it may not fit in a single extraction call even with Opus's context window.

**Fix:** For the download phase, `tools/03_download_and_scan.py` handles auto-chunking of large documents. But the extraction phase is per-statute -- if a statute's markdown is too large for one call, you need to split it manually before feeding it in. Split on chapter, part, or section boundaries (not arbitrary token counts). Each chunk gets its own extraction call, and you combine the results afterward.

This is a v0.1 limitation. Auto-chunking for extraction is on the roadmap but not yet implemented. See the [jurisdiction adaptation guide](jurisdiction-adaptation.md) for more context on chunking strategies.

## Large statutes: what to know

The Australian Corporations Act 2001 is the biggest statute in the corpus at 4,826 pages. The download phase (`tools/03_download_and_scan.py`) handles this -- it auto-chunks documents that exceed 200,000 tokens, splitting on chapter, part, and section markers.

But the extraction phase does not auto-chunk. If you are extracting a statute whose markdown is larger than roughly 200,000 tokens (you can estimate with `wc -w` and divide by 0.75 for a rough token count), you need to split it into volumes yourself before running the extraction command on each piece.

This is a known v0.1 limitation, not a design choice. The toolkit handles chunking in the download phase because it has structural markers to split on. Extraction chunking requires more careful handling -- you need to preserve context across chunks so the model understands where each section fits in the act's overall structure. That is v0.2 work.

For most statutes in the Australian federal corpus, this is not an issue. The Corporations Act is the outlier. If you are adapting the toolkit to other jurisdictions, check your largest statutes early and plan accordingly.

## Reference

- [Claude Code CLI Reference](https://code.claude.com/docs/en/cli-reference)
- [Structured Outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- [Prompt Caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [anthropics/claude-code#41788](https://github.com/anthropics/claude-code/issues/41788) -- Max plan rate-limit discussion
- [anthropics/claude-code#46829](https://github.com/anthropics/claude-code/issues/46829) -- Cache TTL regression
