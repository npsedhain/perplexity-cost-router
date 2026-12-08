# Study report

Latest cell per task, arm, and repeat: 777.
Task-arm pairs with more than one repeat that agree on pass/fail: 228 of 259.

## Pass rate by arm and category

| category | endpoint | model | code_mode | trials | successes | pass_rate | wilson_low | wilson_high | mean_cost_usd | cost_per_success_usd |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| code-structured | agent | google/gemini-3.8-flash | off | 30 | 29 | 0.9667 | 0.8333 | 0.9941 | 0.005178 | 0.005357 |
| code-structured | agent | perplexity/glm-5.3 | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.002007 | 0.002007 |
| code-structured | agent | perplexity/glm-5.3-flash | off | 30 | 23 | 0.7667 | 0.5907 | 0.8821 | 0.000525 | 0.000685 |
| code-structured | agent | xai/grok-4.7 | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.007801 | 0.007801 |
| code-structured | orchestrator | perplexity/deepseek-v4.1-flash | off | 30 | 26 | 0.8667 | 0.7032 | 0.9469 | 0.000000 | 0.000000 |
| code-structured | orchestrator | perplexity/glm-5.3-flash | off | 30 | 27 | 0.9000 | 0.7438 | 0.9654 | 0.000000 | 0.000000 |
| multi-step-calc | agent | google/gemini-3.8-flash | off | 30 | 26 | 0.8667 | 0.7032 | 0.9469 | 0.002826 | 0.003261 |
| multi-step-calc | agent | perplexity/glm-5.3 | off | 30 | 26 | 0.8667 | 0.7032 | 0.9469 | 0.004510 | 0.005203 |
| multi-step-calc | agent | perplexity/glm-5.3-flash | off | 30 | 24 | 0.8000 | 0.6269 | 0.9050 | 0.000447 | 0.000558 |
| multi-step-calc | agent | xai/grok-4.7 | off | 30 | 26 | 0.8667 | 0.7032 | 0.9469 | 0.018638 | 0.020071 |
| multi-step-calc | orchestrator | perplexity/deepseek-v4.1-flash | off | 30 | 27 | 0.9000 | 0.7438 | 0.9654 | 0.000000 | 0.000000 |
| multi-step-calc | orchestrator | perplexity/glm-5.3-flash | off | 30 | 23 | 0.7667 | 0.5907 | 0.8821 | 0.000000 | 0.000000 |
| no-search-reasoning | agent | google/gemini-3.8-flash | off | 30 | 29 | 0.9667 | 0.8333 | 0.9941 | 0.002608 | 0.002698 |
| no-search-reasoning | agent | perplexity/glm-5.3 | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.001327 | 0.001327 |
| no-search-reasoning | agent | perplexity/glm-5.3-flash | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.000138 | 0.000138 |
| no-search-reasoning | agent | xai/grok-4.7 | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.005860 | 0.005860 |
| no-search-reasoning | orchestrator | perplexity/deepseek-v4.1-flash | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.000000 | 0.000000 |
| no-search-reasoning | orchestrator | perplexity/glm-5.3-flash | off | 30 | 29 | 0.9667 | 0.8333 | 0.9941 | 0.000000 | 0.000000 |
| web-lookup | agent | google/gemini-3.8-flash | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.023395 | 0.023395 |
| web-lookup | agent | google/gemini-3.8-flash | on | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.027703 | 0.027703 |
| web-lookup | agent | perplexity/glm-5.3 | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.049337 | 0.049337 |
| web-lookup | agent | perplexity/glm-5.3 | on | 30 | 29 | 0.9667 | 0.8333 | 0.9941 | 0.027338 | 0.028280 |
| web-lookup | agent | perplexity/glm-5.3-flash | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.013110 | 0.013110 |
| web-lookup | agent | perplexity/glm-5.3-flash | on | 30 | 24 | 0.8000 | 0.6269 | 0.9050 | 0.012272 | 0.015340 |
| web-lookup | agent | xai/grok-4.7 | off | 29 | 29 | 1.0000 | 0.8830 | 1.0000 | 0.071163 | 0.071163 |
| web-lookup | agent | xai/grok-4.7 | on | 28 | 28 | 1.0000 | 0.8794 | 1.0000 | 0.045332 | 0.045332 |

## Cost per success by arm

| endpoint | model | code_mode | trials | successes | pass_rate | wilson_low | wilson_high | mean_cost_usd | total_cost_usd | cost_per_success_usd | pareto |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| agent | google/gemini-3.8-flash | off | 120 | 114 | 0.9500 | 0.8952 | 0.9769 | 0.008502 | 1.020250 | 0.008950 | True |
| agent | google/gemini-3.8-flash | on | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.027703 | 0.831100 | 0.027703 | True |
| agent | perplexity/glm-5.3 | off | 120 | 116 | 0.9667 | 0.9174 | 0.9870 | 0.014295 | 1.715440 | 0.014788 | True |
| agent | perplexity/glm-5.3 | on | 30 | 29 | 0.9667 | 0.8333 | 0.9941 | 0.027338 | 0.820130 | 0.028280 | False |
| agent | perplexity/glm-5.3-flash | off | 120 | 107 | 0.8917 | 0.8234 | 0.9356 | 0.003555 | 0.426600 | 0.003987 | False |
| agent | perplexity/glm-5.3-flash | on | 30 | 24 | 0.8000 | 0.6269 | 0.9050 | 0.012272 | 0.368160 | 0.015340 | False |
| agent | xai/grok-4.7 | off | 119 | 115 | 0.9664 | 0.9168 | 0.9869 | 0.025602 | 2.995410 | 0.026047 | False |
| agent | xai/grok-4.7 | on | 28 | 28 | 1.0000 | 0.8794 | 1.0000 | 0.045332 | 1.269290 | 0.045332 | False |
| orchestrator | perplexity/deepseek-v4.1-flash | off | 90 | 83 | 0.9222 | 0.8481 | 0.9618 | 0.000000 | 0.000000 | 0.000000 | True |
| orchestrator | perplexity/glm-5.3-flash | off | 90 | 79 | 0.8778 | 0.7943 | 0.9304 | 0.000000 | 0.000000 | 0.000000 | False |

## Code Mode on web tasks

| code_mode | trials | successes | pass_rate | mean_cost_usd | mean_searches | cost_per_success_usd |
| --- | --- | --- | --- | --- | --- | --- |
| off | 119 | 119 | 1.0000 | 0.038983 | 3.0504 | 0.038983 |
| on | 118 | 111 | 0.9407 | 0.027870 | 4.4915 | 0.029628 |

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

## Coverage

Attempts: 794
Latest cells: 777
Recorded spend USD: 9.46276
Max repeat: 3
Compared pairs: 259
Disagree pairs: 31
Disagree tasks: 18
Tasks: 40
All-pass tasks: 22
Empty answers: 31
Empty at 4096: 23
Empty at 2048: 5
Empty other: 3
Grade v1 rows: 747
Calc decisions: 10
Calc fallbacks: 7
Missing cells:
- web-world-cup-titles | agent | xai/grok-4.7 | code_mode=off | repeat=3 | no row
- web-world-cup-titles | agent | xai/grok-4.7 | code_mode=on | repeat=2 | no row
- web-world-cup-titles | agent | xai/grok-4.7 | code_mode=on | repeat=3 | no row
Error cells:
- calc-compound | agent | xai/grok-4.7 | code_mode=off | repeat=2 | timeout: ReadTimeout
- calc-compound | agent | xai/grok-4.7 | code_mode=off | repeat=3 | timeout: ReadTimeout

## Charts

- `results/charts/cost_vs_pass_rate.png`
- `results/charts/router_vs_arms.png`
