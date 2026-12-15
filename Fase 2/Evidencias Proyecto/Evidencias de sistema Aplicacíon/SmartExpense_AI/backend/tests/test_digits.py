import pytest

pytest.importorskip("numpy")

import numpy as np

from app.services.digit_model import build_dataset, fit, predict


def test_digit_classifier_survives_occlusion():
    features, labels = build_dataset(100, seed=1, occlude=True)
    model = fit(features, labels, seed=1, epochs=70)
    held_x, held_y = build_dataset(25, seed=99, occlude=True)
    predicted = predict(model, held_x)
    accuracy = float((predicted == held_y).mean())
    assert accuracy > 0.85
    assert model["W"].shape == (256, 10)
    assert np.isfinite(model["W"]).all()
