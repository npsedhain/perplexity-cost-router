# Cost per success

Cells: 777.

## Endpoint × model × code mode

| endpoint | model | code_mode | runs | successes | success_rate | total_cost_usd | mean_cost_usd | cost_per_success_usd | unpriced_runs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| agent | google/gemini-3.8-flash | off | 120 | 114 | 0.9500 | 1.026470 | 0.008554 | 0.009004 | 0 |
| agent | google/gemini-3.8-flash | on | 30 | 30 | 1.0000 | 0.831100 | 0.027703 | 0.027703 | 0 |
| agent | perplexity/glm-5.3 | off | 120 | 116 | 0.9667 | 1.724570 | 0.014371 | 0.014867 | 0 |
| agent | perplexity/glm-5.3 | on | 30 | 29 | 0.9667 | 0.820130 | 0.027338 | 0.028280 | 0 |
| agent | perplexity/glm-5.3-flash | off | 120 | 107 | 0.8917 | 0.427630 | 0.003564 | 0.003997 | 0 |
| agent | perplexity/glm-5.3-flash | on | 30 | 24 | 0.8000 | 0.368160 | 0.012272 | 0.015340 | 0 |
| agent | xai/grok-4.7 | off | 119 | 115 | 0.9664 | 2.995410 | 0.025602 | 0.026047 | 2 |
| agent | xai/grok-4.7 | on | 28 | 28 | 1.0000 | 1.269290 | 0.045332 | 0.045332 | 0 |
| orchestrator | perplexity/deepseek-v4.1-flash | off | 90 | 83 | 0.9222 | 0.000000 | 0.000000 | 0.000000 | 0 |
| orchestrator | perplexity/glm-5.3-flash | off | 90 | 79 | 0.8778 | 0.000000 | 0.000000 | 0.000000 | 0 |

## By category

| category | endpoint | model | code_mode | runs | successes | success_rate | total_cost_usd | mean_cost_usd | cost_per_success_usd | unpriced_runs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| code-structured | agent | google/gemini-3.8-flash | off | 30 | 29 | 0.9667 | 0.155350 | 0.005178 | 0.005357 | 0 |
| code-structured | agent | perplexity/glm-5.3 | off | 30 | 30 | 1.0000 | 0.060220 | 0.002007 | 0.002007 | 0 |
| code-structured | agent | perplexity/glm-5.3-flash | off | 30 | 23 | 0.7667 | 0.015760 | 0.000525 | 0.000685 | 0 |
| code-structured | agent | xai/grok-4.7 | off | 30 | 30 | 1.0000 | 0.234030 | 0.007801 | 0.007801 | 0 |
| code-structured | orchestrator | perplexity/deepseek-v4.1-flash | off | 30 | 26 | 0.8667 | 0.000000 | 0.000000 | 0.000000 | 0 |
| code-structured | orchestrator | perplexity/glm-5.3-flash | off | 30 | 27 | 0.9000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| multi-step-calc | agent | google/gemini-3.8-flash | off | 30 | 26 | 0.8667 | 0.091010 | 0.003034 | 0.003500 | 0 |
| multi-step-calc | agent | perplexity/glm-5.3 | off | 30 | 26 | 0.8667 | 0.144420 | 0.004814 | 0.005555 | 0 |
| multi-step-calc | agent | perplexity/glm-5.3-flash | off | 30 | 24 | 0.8000 | 0.014430 | 0.000481 | 0.000601 | 0 |
| multi-step-calc | agent | xai/grok-4.7 | off | 30 | 26 | 0.8667 | 0.521850 | 0.018638 | 0.020071 | 2 |
| multi-step-calc | orchestrator | perplexity/deepseek-v4.1-flash | off | 30 | 27 | 0.9000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| multi-step-calc | orchestrator | perplexity/glm-5.3-flash | off | 30 | 23 | 0.7667 | 0.000000 | 0.000000 | 0.000000 | 0 |
| no-search-reasoning | agent | google/gemini-3.8-flash | off | 30 | 29 | 0.9667 | 0.078250 | 0.002608 | 0.002698 | 0 |
| no-search-reasoning | agent | perplexity/glm-5.3 | off | 30 | 30 | 1.0000 | 0.039820 | 0.001327 | 0.001327 | 0 |
| no-search-reasoning | agent | perplexity/glm-5.3-flash | off | 30 | 30 | 1.0000 | 0.004140 | 0.000138 | 0.000138 | 0 |
| no-search-reasoning | agent | xai/grok-4.7 | off | 30 | 30 | 1.0000 | 0.175790 | 0.005860 | 0.005860 | 0 |
| no-search-reasoning | orchestrator | perplexity/deepseek-v4.1-flash | off | 30 | 30 | 1.0000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| no-search-reasoning | orchestrator | perplexity/glm-5.3-flash | off | 30 | 29 | 0.9667 | 0.000000 | 0.000000 | 0.000000 | 0 |
| web-lookup | agent | google/gemini-3.8-flash | off | 30 | 30 | 1.0000 | 0.701860 | 0.023395 | 0.023395 | 0 |
| web-lookup | agent | google/gemini-3.8-flash | on | 30 | 30 | 1.0000 | 0.831100 | 0.027703 | 0.027703 | 0 |
| web-lookup | agent | perplexity/glm-5.3 | off | 30 | 30 | 1.0000 | 1.480110 | 0.049337 | 0.049337 | 0 |
| web-lookup | agent | perplexity/glm-5.3 | on | 30 | 29 | 0.9667 | 0.820130 | 0.027338 | 0.028280 | 0 |
| web-lookup | agent | perplexity/glm-5.3-flash | off | 30 | 30 | 1.0000 | 0.393300 | 0.013110 | 0.013110 | 0 |
| web-lookup | agent | perplexity/glm-5.3-flash | on | 30 | 24 | 0.8000 | 0.368160 | 0.012272 | 0.015340 | 0 |
| web-lookup | agent | xai/grok-4.7 | off | 29 | 29 | 1.0000 | 2.063740 | 0.071163 | 0.071163 | 0 |
| web-lookup | agent | xai/grok-4.7 | on | 28 | 28 | 1.0000 | 1.269290 | 0.045332 | 0.045332 | 0 |

## Charts

- `results/charts/cost_per_success.png`
- `results/charts/success_rate.png`
- `results/charts/mean_cost.png`

Generated from the runs log: 794 attempt(s) covering 777 cell(s). Recorded cost on those attempts is 9.46276 USD.
Attempts for the same cell are collapsed: cost is the sum, pass/fail is the latest row. total_cost_usd sums rows that recorded a cost. unpriced_runs had no cost. mean_cost_usd divides by priced runs. cost_per_success_usd = total_cost_usd / successes. A blank cost_per_success_usd means zero successes or no priced cost.
