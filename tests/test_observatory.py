"""Regression coverage for evidence integrity and independent decision states."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cxr_auditbench.observatory.register import Register, support
from cxr_auditbench.observatory.sources import Sources, hash_bytes

class ObservatoryTests(unittest.TestCase):
    def test_corruption_and_unsafe_manifest(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "observed.json"
            source.write_bytes(b'{"observed":12}')
            data = dict(id="test", name="root/observed.json", sha256=hash_bytes(source.read_bytes()))
            manifest = root / "manifest.json"
            def load(rows):
                manifest.write_text(json.dumps(rows), encoding="utf-8")
                return Sources(manifest, {"root":root})
            self.assertEqual(load([data]).json("test"), {"observed":12})
            for unsafe in ("root/../observed.json", "root//observed.json", "root/C:/x", "unknown/x"):
                with self.assertRaisesRegex(ValueError, "Unsafe"):
                    load([dict(data, name=unsafe)])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load([data,data])
            source.write_bytes(b'{"observed":13}')
            with self.assertRaisesRegex(ValueError, "digest differs"):
                load([data])

    def setUp(self):
        class Fixture:
            records={"data":{"name":"signed/count.json","sha256":"a"*64,"bytes":12}}
        binding={("pilot","m"):("b"*64,"c"*64,"d"*40,"e"*64),
                 ("expanded","m"):("b"*64,"c"*64,"d"*40,"f"*64)}
        self.r=Register(Fixture(),{"m":{"checkpoint_sha256":"9"*64}},binding)

    def test_measurement_and_decision_separation(self):
        args=("m","pilot","discrimination","Edema","AUROC",0.44,"data","/v")
        key=self.r.add(*args, counts=support(images=25, patients=18, positive_patients=3),
                       interval={"status":"INSUFFICIENT_EVIDENCE","attempted_replicates":1000,"valid_replicates":942})
        record=self.r.records[key]
        self.assertEqual(record["measurement_availability"],"AVAILABLE")
        self.assertEqual(record["statistical_sufficiency"],"INSUFFICIENT_SUPPORT")
        self.assertEqual(record["scientific_decision_eligibility"],"INELIGIBLE")
        self.assertIsNone(record["interval"])
        self.assertNotEqual(key,self.r.add("m","expanded",*args[2:]))
        with self.assertRaisesRegex(ValueError,"collision"):
            self.r.add(*args)

    def test_zero_null_and_inapplicability(self):
        zero=self.r.add("m","pilot","acquisition","All","difference",0,"data","/zero")
        unseen=self.r.add("m","pilot","ood","All","evidence",None,"data","/absent")
        incompatible=self.r.add("m","pilot","reference","All","labels",None,"data","/absent",applicable=False)
        self.assertEqual(self.r.records[zero]["measurement_availability"],"AVAILABLE")
        self.assertIsNone(self.r.records[unseen]["point_estimate"])
        self.assertEqual(self.r.records[incompatible]["decision_status"],"NOT_APPLICABLE")

    def test_original_decision_rules(self):
        rule={"direction":"higher_is_better","pass":.7,"warn":.6,"use_confidence_bound":True}
        for decision,value in (("PASS",.8),("WARN",.65),("FAIL",.5)):
            key=self.r.add("m","pilot","discrimination","Edema","AUROC",value,"data","/v",rule=rule,
                           counts=support(images=125),interval={"interval":[value-.01,value+.01]},condition=decision)
            self.assertEqual(self.r.records[key]["decision_status"],decision)

    def test_release_requires_independently_trusted_manifest(self):
        from cxr_auditbench.observatory.verify_release import verify, MANIFEST
        with TemporaryDirectory() as directory:
            root=Path(directory)
            first=root/"index.html"
            first.write_bytes(b"approved")
            manifest=root/MANIFEST
            data=dict(schema="cxr-observatory-manifest-1",release="v0.1.0-rc.1",
                      files={first.name:hash_bytes(first.read_bytes())})
            manifest.write_text(json.dumps(data),encoding="utf-8")
            anchor=hash_bytes(manifest.read_bytes())
            self.assertEqual(verify(root,anchor),1)
            first.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError,"File digest differs"):
                verify(root,anchor)
            data["files"][first.name]=hash_bytes(first.read_bytes())
            manifest.write_text(json.dumps(data),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"independently trusted"):
                verify(root,anchor)

    def test_evidence_edition_requires_its_source_manifest_pin(self):
        from cxr_auditbench.observatory.verify_release import verify, MANIFEST

        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / MANIFEST
            data = dict(schema="cxr-observatory-manifest-1", release="v0.1.0-evidence.2", files={})
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "edition provenance"):
                verify(root, hash_bytes(manifest.read_bytes()))
            data.update(base_release="v0.1.0-rc.1", validation_source_manifest_sha256="a" * 64)
            manifest.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(verify(root, hash_bytes(manifest.read_bytes())), 0)

    def test_explicit_adjusted_interval_is_not_nominal_95(self):
        key=self.r.add("m","pilot","discrimination","Edema","AUROC",.45,"data","/v",
                       confidence_level=.99,interval={"interval":[.25,.67]})
        item=self.r.records[key]
        self.assertEqual(item["confidence_level"],.99)
        self.assertEqual(item["limitation_category"],"NEUTRAL_MEASUREMENT")
        self.assertEqual(item["limitation_validation"],"NOT_CLAIMED")
