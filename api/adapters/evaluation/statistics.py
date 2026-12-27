"""`Statistics` with SciPy. Imported only when used, in the worker: SciPy is large, and the API process shows stored
results instead of computing them."""

from collections.abc import Sequence

SEED = 0
"""The same answers always give the same interval."""


class ScipyStatistics:
    def mean_interval(self, differences: Sequence[float]) -> tuple[float, float]:
        if len(set(differences)) == 1:  # Resampling equal values has no spread to measure.
            return differences[0], differences[0]
        from numpy import mean  # noqa: PLC0415 - a costly load, see the module docstring
        from scipy.stats import bootstrap  # noqa: PLC0415

        found = bootstrap((list(differences),), mean, method="percentile", rng=SEED).confidence_interval
        return float(found.low), float(found.high)

    def sign_test(self, better: int, worse: int) -> float:
        from scipy.stats import binomtest  # noqa: PLC0415

        return float(binomtest(better, better + worse, 0.5).pvalue)
