# Router evaluation

Offline replay of recorded runs. Not a new API call.
Recorded attempts in the file: 794.
Train tasks: web-iso-france, web-gold-atomic, web-calling-code-sum, web-world-cup-titles, web-border-diff, web-first-olympics-sum, web-atomic-sum, web-lowest-boiling, calc-compound, calc-population-sd, calc-linear-sum, calc-npv, calc-divisible-xor, calc-annuity, calc-heron, calc-break-even, code-invoice, code-meeting, code-bom, code-sets, code-stats, code-cipher, code-weekday, code-passwords, reason-affirm-consequent, reason-some-roses, reason-clock, reason-look-and-say, reason-knight, reason-guilty, reason-age, reason-wason.
Holdout tasks: web-iso-numeric-sum, web-highest-city, calc-weighted-mean, calc-bayes, code-line-total, code-gradebook, reason-divisible, reason-monty.
always_best arm: agent google/gemini-3.8-flash code_mode=on
always_cheapest arm: orchestrator perplexity/deepseek-v4.1-flash code_mode=off

success_per_dollar = successes / total_cost_usd. Blank when the cost is missing or zero.
cost_per_success_usd = total_cost_usd / successes. Blank when there are no successes.
inapplicable means the selected arm cannot serve that task; it counts as a scored failure with cost 0.
missing means the log does not contain a run the policy needed; it is not counted as a failure.

| policy | trials_scored | trials_missing | successes | total_cost_usd | success_rate | success_per_dollar | cost_per_success_usd |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cascade | 24 |  | 24 | 0.167690 | 1.0000 | 143.121236 | 0.006987 |
| classifier | 24 |  | 23 | 0.119890 | 0.9583 | 191.842522 | 0.005213 |
| always_best | 24 |  | 6 | 0.288960 | 0.2500 | 20.764120 | 0.048160 |
| always_cheapest | 24 |  | 18 | 0.000000 | 0.7500 |  | 0.000000 |

# Router leave-one-task-out

Minimum pass rate: 0.90.
Training cells are the other tasks in the same category.
cost_per_success is total cost divided by successes. Blank when the cost is missing or there are no successes.

| policy | trials | successes | missing | pass_rate | total_cost_usd | cost_per_success_usd |
| --- | --- | --- | --- | --- | --- | --- |
| router | 120 | 110 | 0 | 0.9167 | 0.454310 | 0.004130 |
| oracle | 120 | 120 | 0 | 1.0000 | 0.356430 | 0.002970 |
| agent google/gemini-3.8-flash code_mode=off | 120 | 114 | 0 | 0.9500 | 1.020250 | 0.008950 |
| agent google/gemini-3.8-flash code_mode=on | 30 | 30 | 0 | 1.0000 | 0.831100 | 0.027703 |
| agent perplexity/glm-5.3 code_mode=off | 120 | 116 | 0 | 0.9667 | 1.715440 | 0.014788 |
| agent perplexity/glm-5.3 code_mode=on | 30 | 29 | 0 | 0.9667 | 0.820130 | 0.028280 |
| agent perplexity/glm-5.3-flash code_mode=off | 120 | 107 | 0 | 0.8917 | 0.426600 | 0.003987 |
| agent perplexity/glm-5.3-flash code_mode=on | 30 | 24 | 0 | 0.8000 | 0.368160 | 0.015340 |
| agent xai/grok-4.7 code_mode=off | 119 | 115 | 1 | 0.9664 |  |  |
| agent xai/grok-4.7 code_mode=on | 28 | 28 | 2 | 1.0000 | 1.269290 | 0.045332 |
| orchestrator perplexity/deepseek-v4.1-flash code_mode=off | 90 | 83 | 0 | 0.9222 | 0.000000 | 0.000000 |
| orchestrator perplexity/glm-5.3-flash code_mode=off | 90 | 79 | 0 | 0.8778 | 0.000000 | 0.000000 |

## Chosen arms

| task | category | prompt_length | arm | fallback | reason |
| --- | --- | --- | --- | --- | --- |
| calc-annuity | multi-step-calc | 309 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90; fallback pass_rate 0.889 |
| calc-bayes | multi-step-calc | 260 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90; fallback pass_rate 0.889 |
| calc-break-even | multi-step-calc | 330 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90; fallback pass_rate 0.889 |
| calc-compound | multi-step-calc | 269 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| calc-divisible-xor | multi-step-calc | 174 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90; fallback pass_rate 0.889 |
| calc-heron | multi-step-calc | 210 | agent google/gemini-3.8-flash code_mode=off | false | pass_rate 0.926 cost_per_success 0.003249 |
| calc-linear-sum | multi-step-calc | 124 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90; fallback pass_rate 0.889 |
| calc-npv | multi-step-calc | 220 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90; fallback pass_rate 0.889 |
| calc-population-sd | multi-step-calc | 225 | agent google/gemini-3.8-flash code_mode=off | false | pass_rate 0.926 cost_per_success 0.002945 |
| calc-weighted-mean | multi-step-calc | 214 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90; fallback pass_rate 0.889 |
| code-bom | code-structured | 279 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.002019 |
| code-cipher | code-structured | 283 | orchestrator perplexity/glm-5.3-flash code_mode=off | false | pass_rate 0.963 cost_per_success 0.000000 |
| code-gradebook | code-structured | 368 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.001899 |
| code-invoice | code-structured | 334 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.002048 |
| code-line-total | code-structured | 266 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.002031 |
| code-meeting | code-structured | 294 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.002047 |
| code-passwords | code-structured | 365 | orchestrator perplexity/glm-5.3-flash code_mode=off | false | pass_rate 0.926 cost_per_success 0.000000 |
| code-sets | code-structured | 241 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.002040 |
| code-stats | code-structured | 211 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.002043 |
| code-weekday | code-structured | 319 | agent perplexity/glm-5.3 code_mode=off | false | pass_rate 1.000 cost_per_success 0.002003 |
| reason-affirm-consequent | no-search-reasoning | 173 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-age | no-search-reasoning | 190 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-clock | no-search-reasoning | 262 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-divisible | no-search-reasoning | 211 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-guilty | no-search-reasoning | 255 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-knight | no-search-reasoning | 173 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-look-and-say | no-search-reasoning | 233 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-monty | no-search-reasoning | 311 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-some-roses | no-search-reasoning | 174 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| reason-wason | no-search-reasoning | 358 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.000000 |
| web-atomic-sum | web-lookup | 377 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.012572 |
| web-border-diff | web-lookup | 421 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.013794 |
| web-calling-code-sum | web-lookup | 433 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.012826 |
| web-first-olympics-sum | web-lookup | 455 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.012883 |
| web-gold-atomic | web-lookup | 197 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.014176 |
| web-highest-city | web-lookup | 391 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.013388 |
| web-iso-france | web-lookup | 219 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.014016 |
| web-iso-numeric-sum | web-lookup | 353 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.012671 |
| web-lowest-boiling | web-lookup | 371 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.012804 |
| web-world-cup-titles | web-lookup | 482 | agent perplexity/glm-5.3-flash code_mode=off | false | pass_rate 1.000 cost_per_success 0.011970 |
