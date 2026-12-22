import csv, sys
from math import comb

def load(p):
    return {(r["clase"], r["video"]): r
            for r in csv.DictReader(open(p, encoding="utf-8"))}

a, b = load(sys.argv[1]), load(sys.argv[2])
print("filas pose:", len(a), "| filas gmm:", len(b))
ok = lambda r: r["resultado"] in ("TP", "TN")
for cls in ("fall", "adl"):
    v = [k for k in a if k in b and k[0] == cls]
    n10 = sum(ok(a[k]) and not ok(b[k]) for k in v)   # solo pose acierta
    n01 = sum(ok(b[k]) and not ok(a[k]) for k in v)   # solo GMM acierta
    n = n10 + n01
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(n10, n01) + 1)) / 2**n) if n else 1.0
    print(cls, "n =", len(v), "| n10 =", n10, "| n01 =", n01, "| p exacto =", round(p, 4))