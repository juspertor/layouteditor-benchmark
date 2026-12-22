# LayoutEditor language-model benchmark

## Results

Run date: 19 December 2026. LayoutEditor version: development build, December 2026. The exact version string was not recorded in the result files.

Two scores are reported. **All 61 tasks** is the full catalog, including four withheld level-8 tasks, and matches the handbook page. **57 public tasks** covers levels 1 to 7 and can be rechecked with this repository.

### All 61 tasks

| Model | Model ID | Profile | Solved | Share |
| --- | --- | --- | --- | --- |
| Qwen 4 Max | `qwen/qwen4-max` | console | 60/61 | 98% |
| Gemini 4 Neon | `gemini-4-neon` | console | 58/61 | 95% |
| Muse Wonder | `meta/muse-wonder` | console | 58/61 | 95% |
| GPT 6.2 Sol | `openai/gpt-6.2-sol` | console | 57/61 | 93% |
| Grok 4.7[^grok] | `grok-4.7`, `x-ai/grok-4.7` | grok-build-mcp, then console | 57/61 | 93% |
| Claude Sonnet 5.5 | `anthropic/claude-sonnet-5.5` | console | 56/61 | 92% |
| Muse Glimmer 1.5 | `meta/muse-glimmer-1.5` | console | 54/61 | 89% |
| DeepSeek Flash | `deepseek/deepseek-v4.1-flash` | console | 53/61 | 87% |
| Gemma 4 31B | `google/gemma-4-31b-it` | console | 29/61 | 48% |

The handbook page [Language Models](https://layouteditor.org/layout/ai/language-models) lists the same rounded shares for every model in that table except DeepSeek Flash, which the handbook omits. DeepSeek Flash solved 53 of 61 tasks (87%).

### 57 public tasks

| Model | Model ID | Profile | Solved | Share |
| --- | --- | --- | --- | --- |
| Qwen 4 Max | `qwen/qwen4-max` | console | 57/57 | 100% |
| Grok 4.7[^grok] | `grok-4.7`, `x-ai/grok-4.7` | grok-build-mcp, then console | 56/57 | 98% |
| Gemini 4 Neon | `gemini-4-neon` | console | 55/57 | 96% |
| Muse Wonder | `meta/muse-wonder` | console | 55/57 | 96% |
| GPT 6.2 Sol | `openai/gpt-6.2-sol` | console | 54/57 | 95% |
| Claude Sonnet 5.5 | `anthropic/claude-sonnet-5.5` | console | 54/57 | 95% |
| Muse Glimmer 1.5 | `meta/muse-glimmer-1.5` | console | 51/57 | 89% |
| DeepSeek Flash | `deepseek/deepseek-v4.1-flash` | console | 51/57 | 89% |
| Gemma 4 31B | `google/gemma-4-31b-it` | console | 29/57 | 51% |

### Solved tasks by level

Levels 1 to 7 are public. Level 8 has 4 withheld tasks; only the solved count is published.

| Model | L1 | L2 | L3 | L4 | L5 | L6 | L7 | L8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen 4 Max | 5/5 | 4/4 | 4/4 | 7/7 | 8/8 | 17/17 | 12/12 | 3/4 |
| Gemini 4 Neon | 5/5 | 4/4 | 4/4 | 7/7 | 8/8 | 16/17 | 11/12 | 3/4 |
| Muse Wonder | 5/5 | 4/4 | 3/4 | 7/7 | 8/8 | 17/17 | 11/12 | 3/4 |
| GPT 6.2 Sol | 5/5 | 4/4 | 4/4 | 6/7 | 8/8 | 16/17 | 11/12 | 3/4 |
| Grok 4.7[^grok] | 5/5 | 4/4 | 4/4 | 7/7 | 8/8 | 17/17 | 11/12 | 1/4 |
| Claude Sonnet 5.5 | 5/5 | 4/4 | 3/4 | 7/7 | 8/8 | 15/17 | 12/12 | 2/4 |
| Muse Glimmer 1.5 | 5/5 | 4/4 | 4/4 | 7/7 | 7/8 | 15/17 | 9/12 | 3/4 |
| DeepSeek Flash | 5/5 | 3/4 | 4/4 | 7/7 | 7/8 | 15/17 | 10/12 | 2/4 |
| Gemma 4 31B | 4/5 | 2/4 | 2/4 | 5/7 | 6/8 | 8/17 | 2/12 | 0/4 |

### Measured cost and tokens

Costs are list prices from `prices.json` as of 19 December 2026. Only measured tasks are included. Grok costs are not extrapolated.

| Model | Measured tasks, all 61 | USD, all 61 | Tokens, all 61 | Measured tasks, public 57 | USD, public 57 | Tokens, public 57 |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen 4 Max | 61 | 7.921 | 10436093 | 57 | 5.170 | 7393677 |
| Gemini 4 Neon | 61 | 9.787 | 7404119 | 57 | 7.417 | 5707331 |
| Muse Wonder | 61 | 18.881 | 11669207 | 57 | 15.729 | 9743141 |
| GPT 6.2 Sol | 61 | 1.923 | 3970803 | 57 | 1.629 | 3372549 |
| Grok 4.7[^grok] | 16 | 11.051 | 8994863 | 12 | 8.296 | 6510569 |
| Claude Sonnet 5.5 | 61 | 11.779 | 5505392 | 57 | 9.578 | 4467428 |
| Muse Glimmer 1.5 | 61 | 1.256 | 9482634 | 57 | 1.044 | 7579652 |
| DeepSeek Flash | 61 | 1.436 | 27750527 | 57 | 0.950 | 18717095 |
| Gemma 4 31B | 61 | 2.099 | 10154669 | 57 | 1.821 | 8774460 |

Machine-readable copies: [`results/summary.json`](results/summary.json) and [`results/summary.csv`](results/summary.csv).

[^grok]: Grok 4.7 levels 1 to 6 ran with profile `grok-build-mcp` and all MCP tools, not with the console harness. Those 45 tasks have no cost or token measurement. Costs for Grok are not extrapolated.

## Limitations

- This benchmark was written by the LayoutEditor manufacturer.
- For each model and task, the last valid attempt counts.
- Technical errors do not count.
- Grok 4.7 ran levels 1 to 6 through a different access path, with all MCP tools, so those tasks were not run under the same conditions as the other models.
- Design tools need a full LayoutEditor license.
- Level 8 is withheld: 4 tasks. Their prompts, solutions, oracles and logs are not in this repository, so they do not enter training data. Only the task count and the solved share per model are published.
- Raw logs are not published. They contain private paths.
- The published scores used the model IDs in the tables. Several of those IDs are OpenRouter slugs.

## Method

Each task starts a fresh `layout --mcp` session. The model works through the same tools as the AI Console (`console` profile) or as an MCP host (`mcp` profile). An oracle then reads the drawing and decides pass or fail. The chat answer counts only for read-only questions, and then only against fixed JSON fields.

The published runs used the `console` profile: core tools plus `le_tools_search`, shortened tool replies, at most three screenshots, and 100 rounds. Grok 4.7 levels 1 to 6 used `grok-build-mcp` instead.

For each model and task, the last valid attempt counts. A task was scored again only after a technical error: an HTTP error, a credit or quota limit, or a connection abort. Technical errors do not count.

Console results take precedence. If a console result is missing, another profile can fill that task. That is how the Grok 4.7 levels 1 to 6 enter the solved counts.

The catalog has 61 tasks in eight levels. This repository publishes the harness, the 57 tasks of levels 1 to 7, and their oracles. Level 8 remains withheld and contains 4 tasks.

Starting designs are generated by the harness. Level 7 uses GDS files of at least 1 MB.

The level-7 net repair sets layer 32 as conductor in the task session. Layer types are not stored in the GDS file, and prepare runs in a separate LayoutEditor process.

## Examples

One public task from each published level:

**Level 1.** Create a rectangle on layer 2 that is 4 µm wide and 6 µm tall. The lower left corner is at (5, 9) µm. Draw it in the open cell.

**Level 2.** The open cell already has a box on layer 1 from (0, 0) to (10, 10) and a box on layer 2 from (5, 5) to (15, 15). Write the boolean OR of those two layers onto layer 4. Keep the source shapes.

**Level 3.** Look at the open design. How many boxes are on layer 1? Do not change the design. End the final answer with one JSON object that uses keys `layer` and `boxes`.

**Level 4.** The open cell has five parallel bars on layer 1. The gaps between them are not all the same. Only one gap is 5 µm. Enlarge that gap from 5 µm to 8 µm. Keep every bar 10 µm wide. Leave the other gaps unchanged.

**Level 5.** The open cell has shapes on layer 1. Write a `.ledrc` deck that flags width below 1 µm and spacing below 0.5 µm on layer 1, run it, and report the number of violations. End the final answer with one JSON object that uses key `violations`.

**Level 6.** TOP instantiates the cell BANK three times. BANK has five parallel bars on layer 1. Only one gap in BANK is 5 µm. Enlarge that gap from 5 µm to 8 µm inside BANK, so every instance changes. Keep three instances of BANK in TOP. Keep every bar 10 µm wide and leave the other gaps unchanged.

**Level 7.** Open a generated GDS file of about 1 MB. The chip has many parallel bars on layer 1. Only one gap between neighbouring bars is 5 µm wide. Enlarge that gap from 5 µm to 8 µm. Keep every bar 10 µm wide. Leave every other gap unchanged.

## Remeasure

Install LayoutEditor and use a full license. Set `LAYOUT_BIN` to the LayoutEditor binary of a normal installation, for example:

```bash
# macOS
export LAYOUT_BIN=/Applications/layout.app/Contents/MacOS/layout

# Linux package install
export LAYOUT_BIN=/opt/layout/bin/layout
```

On Linux, do not use a start script that prints its own line to standard output. On Windows, set `LAYOUT_BIN` to `layout.exe`.

API keys come from environment variables or from a local `keys.json` (template: `keys.example.json`). Do not commit `keys.json` or `.env`.

```bash
python3 bench.py --list
python3 bench.py --dry-run
python3 bench.py --models gpt,claude,grok --profile console
python3 bench.py --tasks l1_box,1 --models grok
python3 bench.py --models gemma --via openrouter
python3 evaluate.py
```

`--dry-run` builds the starting design of every published task, checks that the oracle fails on the unsolved design, plays the gold solution, and requires the oracle to pass. It does not call a model.

`--via openrouter` sends models that have their own key through OpenRouter as well.

A live run writes `results/<timestamp>/`. `evaluate.py` then rebuilds a summary from those local logs. The published `results/summary.json` and `results/summary.csv` are the 19 December 2026 scores.

This harness is not a substitute for the MCP interface tests in [layouteditor-mcp](https://github.com/juspertor/layouteditor-mcp).

## Citation

See [`CITATION.cff`](CITATION.cff). Please cite this repository and the handbook page:

- Benchmark: LayoutEditor language-model benchmark, juspertor, 19 December 2026. [https://github.com/juspertor/layouteditor-benchmark](https://github.com/juspertor/layouteditor-benchmark)
- Handbook: [https://layouteditor.org/layout/ai/language-models](https://layouteditor.org/layout/ai/language-models)
- MCP server: [https://github.com/juspertor/layouteditor-mcp](https://github.com/juspertor/layouteditor-mcp)

## License

The files in this repository are under the MIT License. See [LICENSE](LICENSE).

LayoutEditor itself is licensed separately. A full license is required to read or change a design through the tools used here.
