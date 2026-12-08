# Cost per success

Cells: 260.

## Endpoint × model × code mode

| endpoint | model | code_mode | runs | successes | success_rate | total_cost_usd | mean_cost_usd | cost_per_success_usd | unpriced_runs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| agent | google/gemini-3.8-flash | off | 40 | 39 | 0.9750 | 0.282420 | 0.007060 | 0.007242 | 0 |
| agent | google/gemini-3.8-flash | on | 10 | 10 | 1.0000 | 0.257110 | 0.025711 | 0.025711 | 0 |
| agent | perplexity/glm-5.3 | off | 40 | 39 | 0.9750 | 0.524030 | 0.013101 | 0.013437 | 0 |
| agent | perplexity/glm-5.3 | on | 10 | 10 | 1.0000 | 0.241280 | 0.024128 | 0.024128 | 0 |
| agent | perplexity/glm-5.3-flash | off | 40 | 35 | 0.8750 | 0.142120 | 0.003553 | 0.004061 | 0 |
| agent | perplexity/glm-5.3-flash | on | 10 | 6 | 0.6000 | 0.095290 | 0.009529 | 0.015882 | 0 |
| agent | xai/grok-4.7 | off | 40 | 38 | 0.9500 | 0.931060 | 0.023873 | 0.024502 | 1 |
| agent | xai/grok-4.7 | on | 10 | 10 | 1.0000 | 0.472790 | 0.047279 | 0.047279 | 0 |
| orchestrator | perplexity/deepseek-v4.1-flash | off | 30 | 29 | 0.9667 | 0.000000 | 0.000000 | 0.000000 | 0 |
| orchestrator | perplexity/glm-5.3-flash | off | 30 | 25 | 0.8333 | 0.000000 | 0.000000 | 0.000000 | 0 |

## By category

| category | endpoint | model | code_mode | runs | successes | success_rate | total_cost_usd | mean_cost_usd | cost_per_success_usd | unpriced_runs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| code-structured | agent | google/gemini-3.8-flash | off | 10 | 10 | 1.0000 | 0.022480 | 0.002248 | 0.002248 | 0 |
| code-structured | agent | perplexity/glm-5.3 | off | 10 | 10 | 1.0000 | 0.012080 | 0.001208 | 0.001208 | 0 |
| code-structured | agent | perplexity/glm-5.3-flash | off | 10 | 8 | 0.8000 | 0.001200 | 0.000120 | 0.000150 | 0 |
| code-structured | agent | xai/grok-4.7 | off | 10 | 10 | 1.0000 | 0.035000 | 0.003500 | 0.003500 | 0 |
| code-structured | orchestrator | perplexity/deepseek-v4.1-flash | off | 10 | 10 | 1.0000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| code-structured | orchestrator | perplexity/glm-5.3-flash | off | 10 | 9 | 0.9000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| multi-step-calc | agent | google/gemini-3.8-flash | off | 10 | 10 | 1.0000 | 0.027000 | 0.002700 | 0.002700 | 0 |
| multi-step-calc | agent | perplexity/glm-5.3 | off | 10 | 9 | 0.9000 | 0.030630 | 0.003063 | 0.003403 | 0 |
| multi-step-calc | agent | perplexity/glm-5.3-flash | off | 10 | 7 | 0.7000 | 0.002830 | 0.000283 | 0.000404 | 0 |
| multi-step-calc | agent | xai/grok-4.7 | off | 10 | 8 | 0.8000 | 0.120680 | 0.013409 | 0.015085 | 1 |
| multi-step-calc | orchestrator | perplexity/deepseek-v4.1-flash | off | 10 | 9 | 0.9000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| multi-step-calc | orchestrator | perplexity/glm-5.3-flash | off | 10 | 7 | 0.7000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| no-search-reasoning | agent | google/gemini-3.8-flash | off | 10 | 9 | 0.9000 | 0.023730 | 0.002373 | 0.002637 | 0 |
| no-search-reasoning | agent | perplexity/glm-5.3 | off | 10 | 10 | 1.0000 | 0.010740 | 0.001074 | 0.001074 | 0 |
| no-search-reasoning | agent | perplexity/glm-5.3-flash | off | 10 | 10 | 1.0000 | 0.000970 | 0.000097 | 0.000097 | 0 |
| no-search-reasoning | agent | xai/grok-4.7 | off | 10 | 10 | 1.0000 | 0.043450 | 0.004345 | 0.004345 | 0 |
| no-search-reasoning | orchestrator | perplexity/deepseek-v4.1-flash | off | 10 | 10 | 1.0000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| no-search-reasoning | orchestrator | perplexity/glm-5.3-flash | off | 10 | 9 | 0.9000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| web-lookup | agent | google/gemini-3.8-flash | off | 10 | 10 | 1.0000 | 0.209210 | 0.020921 | 0.020921 | 0 |
| web-lookup | agent | google/gemini-3.8-flash | on | 10 | 10 | 1.0000 | 0.257110 | 0.025711 | 0.025711 | 0 |
| web-lookup | agent | perplexity/glm-5.3 | off | 10 | 10 | 1.0000 | 0.470580 | 0.047058 | 0.047058 | 0 |
| web-lookup | agent | perplexity/glm-5.3 | on | 10 | 10 | 1.0000 | 0.241280 | 0.024128 | 0.024128 | 0 |
| web-lookup | agent | perplexity/glm-5.3-flash | off | 10 | 10 | 1.0000 | 0.137120 | 0.013712 | 0.013712 | 0 |
| web-lookup | agent | perplexity/glm-5.3-flash | on | 10 | 6 | 0.6000 | 0.095290 | 0.009529 | 0.015882 | 0 |
| web-lookup | agent | xai/grok-4.7 | off | 10 | 10 | 1.0000 | 0.731930 | 0.073193 | 0.073193 | 0 |
| web-lookup | agent | xai/grok-4.7 | on | 10 | 10 | 1.0000 | 0.472790 | 0.047279 | 0.047279 | 0 |

## Charts

- `results/charts/cost_per_success.png`
- `results/charts/success_rate.png`
- `results/charts/mean_cost.png`

Generated from the runs log: 271 attempt(s) covering 260 cell(s). Recorded cost on those attempts is 2.94610 USD.
Attempts for the same cell are collapsed: cost is the sum, pass/fail is the latest row. total_cost_usd sums rows that recorded a cost. unpriced_runs had no cost. mean_cost_usd divides by priced runs. cost_per_success_usd = total_cost_usd / successes. A blank cost_per_success_usd means zero successes or no priced cost.
