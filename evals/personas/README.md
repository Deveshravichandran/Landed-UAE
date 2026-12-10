# Persona evaluation (week 3)

20 realistic personas (different budgets, visas, preferences), one JSON file each,
with the answer you worked out by hand.

For each persona, the eval script checks that:
- the right tools were called
- every number in the reply matches the budget engine exactly
- recommendations respect the budget and preferences
- no illegal room types are suggested

Results go to `evals/results/` (git-ignored). Report the headline in the main
README, e.g. "Plans matched hand-calculated budgets in 20/20 test cases."
