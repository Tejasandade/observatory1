"""Portable numeric quantile-regression inference, separate from colour models."""
import math


def predict_numeric(model, values):
    result = model['baseline']
    for nodes in model['stages']:
        index = 0
        for _ in range(16):
            value, feature, threshold, left, right, leaf = nodes[index]
            if leaf:
                result += value
                break
            index = left if values[feature] <= threshold else right
        else:
            raise ValueError('Invalid quantile tree depth')
    if not math.isfinite(result): raise ValueError('Nonfinite price forecast')
    return result
