# Threshold sweep (member C, engine)

Seed 42, 5 repeats per image and farmer; `python -m engine.sim.sweep`. T is never applied. Full grid (54 settings x 2 sets x 2 farmers, both halves): `threshold_sweep.csv`.

**Split.** Each set is cut once into a tuning half and a hold-out half (seeded, inside each disease class; hard-photo copies stay with their source photo). Chosen on tuning, reported on hold-out. Images: clean 759 / 755, hard 996 / 933 (tuning / hold-out).

**Selection rule** (written before the hold-out was looked at; tuning half, mistaken farmer, the worse of clean and hard): escalation at most 15.0%; confirmed-wrong-with-0-questions no higher than the default's; then the highest accuracy of confirmed cases; settings within 0.2 point count as equal and the one closest to the default wins.

**Chosen:** confirm_threshold 0.95, min_info_gain_bits 0.02, ood_max_prob 0.4.

## Tuning half

### Clean set, honest farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 98.6% | 0.3% | 40 (1.1%) | 0.04 |
| confirm 0.75 | 98.8% | 0.6% | 35 (0.9%) | 0.05 |
| confirm 0.8 | 98.8% | 0.6% | 35 (0.9%) | 0.05 |
| confirm 0.85 (default) | 98.9% | 0.8% | 35 (0.9%) | 0.07 |
| confirm 0.9 | 99.1% | 1.1% | 30 (0.8%) | 0.09 |
| confirm 0.95 | 99.7% | 2.2% | 10 (0.3%) | 0.16 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 98.9% | 0.8% | 35 (0.9%) | 0.07 |
| gain 0.02 (default) | 98.9% | 0.8% | 35 (0.9%) | 0.07 |
| gain 0.05 | 98.9% | 0.8% | 35 (0.9%) | 0.07 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 98.9% | 0.9% | 35 (0.9%) | 0.07 |
| ood 0.4 (default) | 98.9% | 0.8% | 35 (0.9%) | 0.07 |
| ood 0.5 | 98.9% | 0.8% | 35 (0.9%) | 0.07 |

### Hard set, honest farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 97.2% | 1.0% | 110 (2.2%) | 0.08 |
| confirm 0.75 | 97.4% | 1.1% | 100 (2.0%) | 0.09 |
| confirm 0.8 | 97.6% | 1.4% | 90 (1.8%) | 0.11 |
| confirm 0.85 (default) | 98.1% | 2.1% | 70 (1.4%) | 0.14 |
| confirm 0.9 | 98.4% | 2.9% | 60 (1.2%) | 0.19 |
| confirm 0.95 | 98.6% | 4.3% | 55 (1.1%) | 0.30 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 98.1% | 2.1% | 70 (1.4%) | 0.14 |
| gain 0.02 (default) | 98.1% | 2.1% | 70 (1.4%) | 0.14 |
| gain 0.05 | 98.1% | 2.1% | 70 (1.4%) | 0.14 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 98.0% | 1.9% | 70 (1.4%) | 0.14 |
| ood 0.4 (default) | 98.1% | 2.1% | 70 (1.4%) | 0.14 |
| ood 0.5 | 98.1% | 2.4% | 70 (1.4%) | 0.15 |

### Clean set, mistaken farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 98.3% | 0.4% | 40 (1.1%) | 0.04 |
| confirm 0.75 | 98.5% | 0.6% | 35 (0.9%) | 0.05 |
| confirm 0.8 | 98.6% | 0.8% | 35 (0.9%) | 0.06 |
| confirm 0.85 (default) | 98.7% | 1.3% | 35 (0.9%) | 0.08 |
| confirm 0.9 | 99.0% | 1.9% | 30 (0.8%) | 0.10 |
| confirm 0.95 | 99.5% | 3.2% | 10 (0.3%) | 0.18 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 98.7% | 1.3% | 35 (0.9%) | 0.08 |
| gain 0.02 (default) | 98.7% | 1.3% | 35 (0.9%) | 0.08 |
| gain 0.05 | 98.7% | 1.3% | 35 (0.9%) | 0.08 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 98.7% | 1.3% | 35 (0.9%) | 0.08 |
| ood 0.4 (default) | 98.7% | 1.3% | 35 (0.9%) | 0.08 |
| ood 0.5 | 98.7% | 1.3% | 35 (0.9%) | 0.08 |

### Hard set, mistaken farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 96.9% | 0.9% | 110 (2.2%) | 0.07 |
| confirm 0.75 | 97.1% | 1.1% | 100 (2.0%) | 0.08 |
| confirm 0.8 | 97.5% | 1.6% | 90 (1.8%) | 0.11 |
| confirm 0.85 (default) | 97.8% | 2.3% | 70 (1.4%) | 0.15 |
| confirm 0.9 | 98.2% | 3.3% | 60 (1.2%) | 0.20 |
| confirm 0.95 | 98.5% | 5.8% | 55 (1.1%) | 0.33 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 97.8% | 2.3% | 70 (1.4%) | 0.15 |
| gain 0.02 (default) | 97.8% | 2.3% | 70 (1.4%) | 0.15 |
| gain 0.05 | 97.8% | 2.3% | 70 (1.4%) | 0.15 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 97.7% | 2.1% | 70 (1.4%) | 0.14 |
| ood 0.4 (default) | 97.8% | 2.3% | 70 (1.4%) | 0.15 |
| ood 0.5 | 97.8% | 2.6% | 70 (1.4%) | 0.15 |

## Holdout half

### Clean set, honest farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 97.8% | 0.3% | 75 (2.0%) | 0.02 |
| confirm 0.75 | 97.9% | 0.4% | 75 (2.0%) | 0.02 |
| confirm 0.8 | 98.0% | 0.5% | 70 (1.9%) | 0.03 |
| confirm 0.85 (default) | 98.0% | 0.6% | 70 (1.9%) | 0.04 |
| confirm 0.9 | 98.6% | 1.2% | 50 (1.3%) | 0.08 |
| confirm 0.95 | 98.9% | 2.2% | 35 (0.9%) | 0.14 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 98.0% | 0.6% | 70 (1.9%) | 0.04 |
| gain 0.02 (default) | 98.0% | 0.6% | 70 (1.9%) | 0.04 |
| gain 0.05 | 98.0% | 0.6% | 70 (1.9%) | 0.04 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 98.0% | 0.5% | 70 (1.9%) | 0.04 |
| ood 0.4 (default) | 98.0% | 0.6% | 70 (1.9%) | 0.04 |
| ood 0.5 | 98.0% | 0.8% | 70 (1.9%) | 0.05 |

### Hard set, honest farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 97.7% | 0.6% | 85 (1.8%) | 0.07 |
| confirm 0.75 | 97.8% | 0.8% | 85 (1.8%) | 0.08 |
| confirm 0.8 | 98.3% | 1.4% | 60 (1.3%) | 0.12 |
| confirm 0.85 (default) | 98.6% | 1.9% | 45 (1.0%) | 0.15 |
| confirm 0.9 | 98.9% | 2.3% | 35 (0.8%) | 0.19 |
| confirm 0.95 | 99.0% | 4.0% | 35 (0.8%) | 0.29 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 98.6% | 1.9% | 45 (1.0%) | 0.15 |
| gain 0.02 (default) | 98.6% | 1.9% | 45 (1.0%) | 0.15 |
| gain 0.05 | 98.6% | 1.9% | 45 (1.0%) | 0.15 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 98.6% | 1.8% | 45 (1.0%) | 0.15 |
| ood 0.4 (default) | 98.6% | 1.9% | 45 (1.0%) | 0.15 |
| ood 0.5 | 98.6% | 2.4% | 45 (1.0%) | 0.15 |

### Clean set, mistaken farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 97.7% | 0.3% | 75 (2.0%) | 0.02 |
| confirm 0.75 | 97.6% | 0.3% | 75 (2.0%) | 0.02 |
| confirm 0.8 | 97.8% | 0.5% | 70 (1.9%) | 0.03 |
| confirm 0.85 (default) | 97.8% | 0.6% | 70 (1.9%) | 0.05 |
| confirm 0.9 | 98.3% | 1.3% | 50 (1.3%) | 0.09 |
| confirm 0.95 | 98.9% | 2.6% | 35 (0.9%) | 0.15 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 97.8% | 0.6% | 70 (1.9%) | 0.05 |
| gain 0.02 (default) | 97.8% | 0.6% | 70 (1.9%) | 0.05 |
| gain 0.05 | 97.8% | 0.6% | 70 (1.9%) | 0.05 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 97.8% | 0.5% | 70 (1.9%) | 0.04 |
| ood 0.4 (default) | 97.8% | 0.6% | 70 (1.9%) | 0.05 |
| ood 0.5 | 97.9% | 0.8% | 70 (1.9%) | 0.05 |

### Hard set, mistaken farmer

One at a time: confirm varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| confirm 0.7 | 97.3% | 0.7% | 85 (1.8%) | 0.07 |
| confirm 0.75 | 97.2% | 0.8% | 85 (1.8%) | 0.08 |
| confirm 0.8 | 97.9% | 1.4% | 60 (1.3%) | 0.11 |
| confirm 0.85 (default) | 98.2% | 2.0% | 45 (1.0%) | 0.15 |
| confirm 0.9 | 98.6% | 3.0% | 35 (0.8%) | 0.20 |
| confirm 0.95 | 98.8% | 5.1% | 35 (0.8%) | 0.32 |

One at a time: gain varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| gain 0.01 | 98.2% | 2.0% | 45 (1.0%) | 0.15 |
| gain 0.02 (default) | 98.2% | 2.0% | 45 (1.0%) | 0.15 |
| gain 0.05 | 98.2% | 2.0% | 45 (1.0%) | 0.15 |

One at a time: ood varies, the other two at the default.

| setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|
| ood 0.3 | 98.1% | 1.9% | 45 (1.0%) | 0.15 |
| ood 0.4 (default) | 98.2% | 2.0% | 45 (1.0%) | 0.15 |
| ood 0.5 | 98.2% | 2.6% | 45 (1.0%) | 0.16 |

## Chosen setting against the default, hold-out half

| set | farmer | setting | confirmed accuracy | escalation | confirmed wrong, 0 questions | avg questions |
|---|---|---|---|---|---|---|
| clean | honest | default (0.85 / 0.02 / 0.4) | 98.0% | 0.6% | 70 (1.9%) | 0.04 |
| clean | honest | chosen (0.95 / 0.02 / 0.4) | 98.9% | 2.2% | 35 (0.9%) | 0.14 |
| clean | mistaken | default (0.85 / 0.02 / 0.4) | 97.8% | 0.6% | 70 (1.9%) | 0.05 |
| clean | mistaken | chosen (0.95 / 0.02 / 0.4) | 98.9% | 2.6% | 35 (0.9%) | 0.15 |
| hard | honest | default (0.85 / 0.02 / 0.4) | 98.6% | 1.9% | 45 (1.0%) | 0.15 |
| hard | honest | chosen (0.95 / 0.02 / 0.4) | 99.0% | 4.0% | 35 (0.8%) | 0.29 |
| hard | mistaken | default (0.85 / 0.02 / 0.4) | 98.2% | 2.0% | 45 (1.0%) | 0.15 |
| hard | mistaken | chosen (0.95 / 0.02 / 0.4) | 98.8% | 5.1% | 35 (0.8%) | 0.32 |
