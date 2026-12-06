import importlib.util
import unittest

from cxr_auditbench.evaluation.readiness import (
    aggregate_domain_intervals, cohort_precision, holm_adjust, joint_multilabel_support,
    missing_reference_auc_bounds, patient_weighted_auc, selective_cluster_intervals,
)
from cxr_auditbench.evaluation.spatial_generation import generate_spatial_prediction, gradient_attribution_experiment


class StatisticalReadinessTests(unittest.TestCase):
    def test_operating_points_resample_whole_patients(self):
        labels, scores, groups = [0,1]*4, [.1,.9]*4, ["a","a","b","b","c","c","d","d"]
        result = selective_cluster_intervals(labels,scores,[.4]*8,groups,threshold=.5,max_risk=0,
            min_coverage=.7,min_studies=2,min_class_studies=1,iterations=25,min_class_patients=2,
            min_usable_fraction=.8,seed=3)
        self.assertEqual((result["coverage_at_risk"]["lower"],result["risk_at_coverage"]["upper"]), (1,0))
        unusable = selective_cluster_intervals(labels,scores,[.4]*8,groups,threshold=.5,max_risk=0,
            min_coverage=.7,min_studies=2,min_class_studies=1,iterations=25,min_class_patients=5,
            min_usable_fraction=.8,seed=3)
        self.assertEqual(unusable["coverage_at_risk"]["status"],"insufficient_evidence")

    def test_joint_domain_worst_site(self):
        a, b = ["a","a","b","b"], ["c","c","d","d"]
        result = aggregate_domain_intervals({"ref":([0,1]*2,[0,1]*2,a),"site":([0,1]*2,[1,0]*2,b)},
            reference="ref",design="independent",weighting="patient",iterations=30,
            min_class_patients=2,min_usable_fraction=.8,seed=7)
        self.assertEqual(result["metrics"]["largest_external_gap"]["lower"],1)
        self.assertEqual(result["metrics"]["worst_external_auroc"]["upper"],0)

    def test_support_weights_bound_and_holm(self):
        self.assertAlmostEqual(patient_weighted_auc([1,1,0,1],[.1,.2,.5,.9],["a","a","b","c"]),.5)
        self.assertEqual(joint_multilabel_support({"x":[0,1,None],"y":[0,None,1]},["a","a","b"])["complete_studies"],1)
        self.assertEqual(missing_reference_auc_bounds([0,1],[.1,.9],unscored_studies=2)["lower"],.25)
        self.assertEqual(holm_adjust({"a":.01,"b":.04,"c":.03}), {"a":.03,"c":.06,"b":.06})
        self.assertEqual(cohort_precision([.05])[0]["worst_case_min_independent_patients"],381)


class SpatialReadinessTests(unittest.TestCase):
    identity = dict(model_id="toy",checkpoint_sha256="a"*64,image_sha256="b"*64,reference_sha256="c"*64,
                    source_shape=(12,14),model_shape=(2,4),crop=(2,3,10,11))

    def test_box_projection_and_classification_applicability(self):
        class Adapter:
            checkpoint_sha256 = "a"*64
            def predict_boxes(self,_):
                return [[1,0,4,2]]
        result = generate_spatial_prediction(Adapter(),None,task="bounding_boxes",**self.identity)
        self.assertEqual(result["boxes"],[[5,2,11,10]])
        self.assertEqual(generate_spatial_prediction(None,None,task="classification_only",**self.identity)["status"],
                         "not_applicable")

    @unittest.skipUnless(importlib.util.find_spec("torch"),"Torch inference extra required.")
    def test_real_parameter_reset_and_map_replay_on_toy_model(self):
        import torch
        model=torch.nn.Sequential(torch.nn.Flatten(),torch.nn.Linear(8,2))
        with torch.no_grad():
            model[1].weight.fill_(.25)
        options=dict(label_index=0,randomize_submodule="1",seed=77,reference_roi=[(0,0)],**self.identity)
        outcome=gradient_attribution_experiment(model,torch.ones((1,1,2,4)),**options)
        self.assertTrue(outcome["parameter_reset_verified"])
        self.assertEqual(outcome["experiment"]["map_digests"]["reference"],outcome["experiment"]["map_digests"]["repeat"])
        self.assertNotEqual(outcome["experiment"]["map_digests"]["reference"],outcome["experiment"]["map_digests"]["randomized"])
        self.assertAlmostEqual(outcome["comparisons"]["repeat_cosine"],1)
        self.assertTrue(torch.all(model[1].weight == .25))


    @unittest.skipUnless(importlib.util.find_spec("torch"), "Torch inference extra required.")
    def test_xrv_interface_binds_png16_geometry_and_runs_head_reset(self):
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import torch
        from PIL import Image
        from cxr_auditbench.adapters.torchxrayvision import TorchXRayVisionModel

        class SyntheticTrunk(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.classifier = torch.nn.Linear(1,1)
                with torch.no_grad():
                    self.classifier.weight.fill_(.25)

            def features2(self, image):
                return image.mean(dim=(2,3))

        model = TorchXRayVisionModel.__new__(TorchXRayVisionModel)
        model.model = SyntheticTrunk()
        model.device = torch.device("cpu")
        model.labels = ("Edema",)
        model.output_indexes = (0,)
        model.variant = "mimic_ch"
        model.checkpoint_sha256 = "a"*64
        with TemporaryDirectory() as folder:
            path = Path(folder) / "generated.png"
            Image.new("I;16",(8,5),12000).save(path)
            outcome = model.attribution_experiment_png16(
                path,expected_sha256=sha256(path.read_bytes()).hexdigest(),output_label="Edema",
                reference_roi=[(10,10)],reference_sha256="c"*64,seed=77,
            )
        self.assertEqual(outcome["experiment"]["crop"],[0,2,5,7])
        self.assertEqual(outcome["experiment"]["identity"]["checkpoint_sha256"],"a"*64)
        self.assertTrue(outcome["parameter_reset_verified"])
        self.assertEqual(outcome["experiment"]["map_digests"]["reference"],outcome["experiment"]["map_digests"]["repeat"])


class TensorInventoryTests(unittest.TestCase):
    def test_inventory_covers_values_and_rejects_bad_extent(self):
        import json
        import struct
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.verify_tensor_only_xrv import inspect_tensor_file
        with TemporaryDirectory() as root:
            path=Path(root)/"toy.safetensors"
            payload=struct.pack("<f",.25)
            for size in (4,3):
                header=json.dumps({"layer":{"dtype":"F32","shape":[1],"data_offsets":[0,size]}}).encode()
                path.write_bytes(struct.pack("<Q",len(header))+header+payload)
                if size==4:
                    self.assertEqual(inspect_tensor_file(path)["tensors"]["layer"]["sha256"],sha256(payload).hexdigest())
                else:
                    with self.assertRaisesRegex(ValueError,"byte extent"):
                        inspect_tensor_file(path)
