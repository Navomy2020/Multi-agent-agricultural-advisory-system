Hi Navya, values for the engine config file (from the Day 11 sweep, chosen on a tuning half and checked on a hold-out half):

    confirm_threshold: 0.95      # was 0.85
    max_questions: 3             # unchanged
    min_info_gain_bits: 0.02     # unchanged (0.01 to 0.05 made no real difference)
    ood_max_prob: 0.40           # unchanged (0.30 to 0.50 made no real difference)

What it means for the app: a few more cases (about 3% to 5% instead of 1% to 2%) will go to "send to an expert" instead of a confirmed
answer, and the confirmed answers are right about 1 point more often. Please keep the Escalate screen ready for this. Please do not
apply the temperature T anywhere else; the probabilities already include it. The numbers come from simulated farmers and synthetic
hard photos, so we will re-check when we have real photos.
