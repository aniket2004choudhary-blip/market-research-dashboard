# Hints

Read one only when you are stuck.

1. Dictionaries have `.get(key, default)`.
2. Split on `;`, then split each part on `=` once. `strip()` removes spaces.
3. Drop the `None` values first, because the total depends on it. `collections.Counter` counts.
4. Make a new list with only the scores you want. Check whether it is empty before you divide.
5. Filter to 0-10 first. Passives (7-8) count in the total but in neither group.
6. This is exercise 3 with a condition: `score >= top - 1`.
7. `all(...)` is true when every condition is true.
8. Add the weights where the hit is true, then divide by all the weights. `zip` walks through two lists together.
9. Pooled share = (p1*n1 + p2*n2) / (n1 + n2). Error = square root of p*(1-p)*(1/n1 + 1/n2).
10. `re.findall(r"\d+(?:\.\d+)?", sentence)` finds the numbers.
