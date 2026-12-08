"""Binary confusion counts and rates on mutually observed pixels."""

import numpy as np


def evaluate_mask(pred: np.ndarray, truth: np.ndarray, pixel_area: float) -> tuple[dict, np.ndarray]:
    """Input codes are 0/1/255. Return the summary and a 0=TN,1=TP,2=FP,3=FN overlay."""
    if pred.shape != truth.shape or pred.ndim != 2:
        raise ValueError("prediction/reference shapes must match in 2-D")
    if not np.isfinite(pixel_area) or pixel_area <= 0:
        raise ValueError("pixel area must be finite and positive")
    if not all(np.isin(a, [0, 1, 255]).all() for a in (pred, truth)):
        raise ValueError("prediction/reference must use 0,1,255")
    valid = (pred != 255) & (truth != 255)
    errors = np.full(truth.shape, 255, dtype="uint8")
    errors[valid] = 0
    errors[valid & (pred == 1) & (truth == 1)] = 1
    errors[valid & (pred == 1) & (truth == 0)] = 2
    errors[valid & (pred == 0) & (truth == 1)] = 3
    tn, tp, fp, fn = (int((errors == i).sum()) for i in range(4))
    n = tp + tn + fp + fn
    reasons = {}
    result = dict(TP=tp, TN=tn, FP=fp, FN=fn, evaluated_pixels=n,
                  confusion_matrix=[[tn, fp], [fn, tp]],
                  matrix_order="rows actual 0,1; columns predicted 0,1")
    for key, a, b, why in [
        ("precision", tp, tp+fp, "no predicted positives"),
        ("recall", tp, tp+fn, "no reference positives"),
        ("f1", 2*tp, 2*tp+fp+fn, "no positive pixels in either mask"),
        ("iou", tp, tp+fp+fn, "no positive pixels in either mask"),
        ("accuracy", tp+tn, n, "empty evaluation domain"),
        ("prevalence", tp+fn, n, "empty evaluation domain"),
    ]:
        result[key] = a / b if b else None
        if not b:
            reasons[key] = why
    same_domain = np.array_equal(pred != 255, truth != 255)
    result["area_error_m2"] = (fp-fn) * pixel_area if same_domain and n else None
    if result["area_error_m2"] is None:
        reasons["area_error_m2"] = "different coverage or empty domain"
    result["undefined_reasons"] = reasons
    return result, errors
