"""Identity-bound spatial outputs and repeatable gradient controls."""
from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
import re

from .diagnostics import summarize_attribution_controls, summarize_attribution_roi


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _identity(model_id, checkpoint_sha256, image_sha256, reference_sha256):
    hashes = (checkpoint_sha256, image_sha256, reference_sha256)
    if not isinstance(model_id, str) or not model_id.strip() or any(
        not isinstance(v, str) or re.fullmatch("[0-9a-f]{64}", v) is None for v in hashes
    ):
        raise ValueError("Model, verified checkpoint, image and independent reference identity are required.")
    return dict(model_id=model_id, checkpoint_sha256=checkpoint_sha256,
                image_sha256=image_sha256, reference_sha256=reference_sha256)


def _frame(source_shape, model_shape, crop):
    if any(len(v) != n or any(type(i) is not int for i in v)
           for v, n in ((source_shape, 2), (model_shape, 2), (crop, 4))):
        raise ValueError("Provide source/model height-width and integer crop edges.")
    h, w = source_shape
    y0, x0, y1, x1 = crop
    if min(model_shape) <= 0 or not (0 <= y0 < y1 <= h and 0 <= x0 < x1 <= w):
        raise ValueError("Invalid crop or frame dimensions.")
    return y0, x0, (y1-y0)/model_shape[0], (x1-x0)/model_shape[1]


def generate_spatial_prediction(adapter, image, *, task, model_id, checkpoint_sha256, image_sha256,
                                reference_sha256, source_shape, model_shape, crop):
    """Generate boxes in verified source coordinates from a localization adapter.

    The adapter receives a preprocessed image with known model geometry. Mask
    resampling requires a separately declared physical-space contract.
    """
    identity = _identity(model_id, checkpoint_sha256, image_sha256, reference_sha256)
    if task == "classification_only":
        return dict(status="not_applicable", identity=identity, reason="classification_only")
    if task != "bounding_boxes" or getattr(adapter, "checkpoint_sha256", None) != checkpoint_sha256:
        raise ValueError("Require a compatible adapter loaded from the verified checkpoint.")
    dy, dx, sy, sx = _frame(source_shape, model_shape, crop)
    rows = []
    h, w = model_shape
    for raw in adapter.predict_boxes(image):
        if len(raw) != 4 or any(isinstance(v,bool) or not isfinite(v) for v in raw):
            raise ValueError("Invalid model-space box.")
        x0, y0, x1, y1 = raw
        if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
            raise ValueError("Model-space box lies outside the declared frame.")
        rows.append([dx+x0*sx, dy+y0*sy, dx+x1*sx, dy+y1*sy])
    evidence = dict(identity=identity, task=task, source_shape=list(source_shape),
                    model_shape=list(model_shape), crop=list(crop), boxes=rows,
                    semantics="half_open_xyxy_in_original_frame")
    return dict(status="generated", **evidence, artifact_sha256=_digest(evidence))


def gradient_attribution_experiment(model, image, *, label_index, randomize_submodule, seed,
                                    model_id, checkpoint_sha256, image_sha256, reference_sha256, reference_roi,
                                    model_shape, source_shape, crop):
    """Generate signed input gradients, a repeat, and a seeded parameter reset control.

    The caller supplies the verified loaded FP32 model and digest-bound input.
    Outputs live in model coordinates; the source/crop geometry is persisted.
    """
    import torch

    identity = _identity(model_id, checkpoint_sha256, image_sha256, reference_sha256)
    _frame(source_shape, model_shape, crop)
    if (not isinstance(image, torch.Tensor) or image.device.type != "cpu" or image.dtype != torch.float32
            or image.ndim != 4 or image.shape[0] != 1 or tuple(image.shape[-2:]) != tuple(model_shape)
            or not torch.isfinite(image).all() or type(label_index) is not int or label_index < 0
            or type(seed) is not int or not 0 <= seed < 2**63):
        raise ValueError("Attribution requires one finite CPU FP32 input, an output index and a seed.")
    frozen_model = deepcopy(model).eval()
    randomized = deepcopy(frozen_model)
    target = randomized.get_submodule(randomize_submodule)
    reset = getattr(target, "reset_parameters", None)
    if not callable(reset) or not any(True for _ in target.parameters(recurse=False)):
        raise ValueError("Specify a parameter-bearing layer with a reproducible reset.")
    before = [v.detach().clone() for v in target.parameters(recurse=False)]
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        reset()
    if all(torch.equal(old,new) for old,new in zip(before,target.parameters(recurse=False))):
        raise ValueError("The requested control did not change layer parameters.")

    def attribution(network):
        x = image.detach().clone().requires_grad_(True)
        logits = network(x)
        if not isinstance(logits,torch.Tensor) or logits.ndim != 2 or logits.shape[0] != 1 or label_index >= logits.shape[1]:
            raise ValueError("Expected one model-native logit vector with the requested label.")
        gradient, = torch.autograd.grad(logits[0,label_index],x)
        values = gradient[0].sum(0).detach().tolist()
        if not all(isfinite(value) for row in values for value in row):
            raise ValueError("Attribution generated non-finite values.")
        return values

    maps = [attribution(net) for net in (frozen_model, frozen_model, randomized)]
    method = "signed_input_gradient_channel_sum"
    names = ("reference","repeat","randomized")
    map_digests = {name:_digest(values) for name,values in zip(names,maps)}
    experiment = dict(identity=identity, source_shape=list(source_shape), model_shape=list(model_shape),
                      crop=list(crop), label_index=label_index, seed=seed, layer=randomize_submodule,
                      method=method, map_digests=map_digests, roi_coordinate_frame="model_pixels")
    dictionaries = [{(y,x): v for y,row in enumerate(values) for x,v in enumerate(row)}
                    for values in maps]
    comparisons = summarize_attribution_controls(
        *dictionaries, frame_shape=model_shape, provenance={
            "attribution_method":method, "reference_run":_digest([experiment,"reference"]),
            "repeat_run":_digest([experiment,"repeat"]), "parameter_randomization_run":_digest([experiment,"randomized"]),
        })
    roi = summarize_attribution_roi(dictionaries[0], reference_roi, frame_shape=model_shape)
    return dict(experiment=experiment, experiment_sha256=_digest(experiment), maps=dict(zip(names,maps)),
                roi=roi, comparisons=comparisons, parameter_reset_verified=True)
