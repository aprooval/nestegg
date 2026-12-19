"""Shared tax arithmetic. NumPy adapters supply elementwise min/max/ceil."""

from math import ceil


def capital_tax(*, preferential, ordinary, zero_max, fifteen_max, minimum=min, maximum=max):
    zero = minimum(preferential, maximum(0, zero_max - ordinary))
    fifteen = minimum(preferential - zero, maximum(0, fifteen_max - ordinary - zero))
    return 0.15 * fifteen + 0.20 * (preferential - zero - fifteen)


def amt_tax(*, income, threshold, low_rate, high_rate, maximum=max):
    income = maximum(0, income)
    return low_rate * income + (high_rate - low_rate) * maximum(0, income - threshold)


def tentative_minimum_tax(
    *,
    income,
    preferential,
    ordinary,
    zero_max,
    fifteen_max,
    threshold,
    low_rate,
    high_rate,
    minimum=min,
    maximum=max,
):
    preferential = minimum(maximum(0, preferential), maximum(0, income))
    rates = dict(threshold=threshold, low_rate=low_rate, high_rate=high_rate, maximum=maximum)
    return minimum(
        amt_tax(income=income, **rates),
        amt_tax(income=income - preferential, **rates)
        + capital_tax(
            preferential=preferential,
            ordinary=ordinary,
            zero_max=zero_max,
            fifteen_max=fifteen_max,
            minimum=minimum,
            maximum=maximum,
        ),
    )


def exemption(*, income, amount, start, rate, maximum=max):
    return maximum(0, amount - rate * maximum(0, income - start))


def investment_surtax(*, income, magi, threshold, rate, minimum=min, maximum=max):
    return rate * maximum(0, minimum(income, magi - threshold))


def exemption_credit(
    *, income, amount, count, threshold, step, reduction, maximum=max, ceiling=ceil
):
    steps = ceiling(maximum(0, income - threshold) / step)
    return maximum(0, count * (amount - reduction * steps))
