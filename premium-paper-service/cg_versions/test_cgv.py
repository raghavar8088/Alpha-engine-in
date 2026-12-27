"""The paper job's candle readings without numba give exactly what the numba lines of the two-year test give. Run where numba is: python test_cgv.py"""
import numpy as np

import cgv_core as K


def test_same():
    assert K.NUMBA, "needs numba"
    g = np.random.default_rng(7)
    n = 60000
    T = 1766000000 // 60 * 60 + 60 * np.arange(n)
    c = 100 * np.exp(np.cumsum(g.normal(0, .0006, n)))
    o = np.r_[c[0], c[:-1]] * (1 + g.normal(0, .0001, n))
    h, l = np.maximum(o, c) * (1 + abs(g.normal(0, .0003, n))), np.minimum(o, c) * (1 - abs(g.normal(0, .0003, n)))
    O, H, L, C = (x.astype("f4") for x in (o, h, l, c))
    seen = set()
    for k in range(6000):
        a = int(g.integers(9000, n - 10))
        z = min(n, a + int(g.integers(0, 6000)))
        side, e = int(g.choice([1, -1])), float(C[a])
        R, w = e * float(g.uniform(.0005, .03)), K.EXITS[int(g.integers(len(K.EXITS)))]
        tmax = float(T[a] + g.integers(60, 400000)) if g.random() < .5 else 1e18
        s1, s2 = np.array([0.]), np.array([0.])
        x = K.leave(T, O, H, L, C, a, z, side, e, R, w[0], w[1], w[2], w[3], w[4], tmax, 2e-4, s1)
        y = K._leave(T, O, H, L, C, a, z, side, e, R, w[0], w[1], w[2], w[3], w[4], tmax, 2e-4, s2)
        assert x[0] == y[0] and x[1] == y[1] and abs(x[2] - y[2]) < 1e-9, (x, y)
        assert x[0] >= 0 or abs(s1[0] - s2[0]) < 1e-12
        seen.add(x[1])
        j = K.ENTRIES[k % 4]
        x, y = K.enter(T, O, H, L, a, z, side, e, R, j, tmax, 2e-4), K._enter(T, O, H, L, a, z, side, e, R, j, tmax, 2e-4)
        assert x[0] == y[0] and x[2] == y[2] and abs(x[1] - y[1]) < 1e-9, (x, y)
        if k % 6 == 0:
            for share in (False, True):
                p, q = np.zeros(6), np.zeros(6)
                K.features(T, O, H, L, C, 0, a, int(T[a]) + 7, side, p, share)
                K._features(T, O, H, L, C, 0, a, int(T[a]) + 7, side, q, share)
                assert (p == q).all(), (p, q)
    print("same; ways out seen:", sorted(seen))


if __name__ == "__main__":
    test_same()
