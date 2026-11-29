"""Validate Qlib's MLP by squared error on the selected instrument pool."""

from qlib.contrib.model.pytorch_nn import DNNModelPytorch  # type: ignore[import-not-found]


class ValidationLossMLP(DNNModelPytorch):
    def get_metric(self, pred, target, index):
        # Upstream early stopping already uses MSE. Report the same criterion
        # with a higher-is-better sign, including for pools below IC's size floor.
        return -(pred - target).square().mean()
