"""Only synthetic bytes and stub frameworks: no real models, images or weights."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cxr_auditbench.adapters import cxr_clip, medclip, model_contract as contract


def digest(value):
    return hashlib.sha256(value).hexdigest()


def cxr_config():
    return {
        "name": "clip_custom", "temperature": 0.07,
        "image_encoder": {"source": "torchvision", "name": "resnet", "pretrained": True},
        "text_encoder": {"source": "huggingface", "name": "emilyalsentzer/Bio_ClinicalBERT", "pooling": "eos"},
        "projection_head": {"name": "linear", "proj_dim": 512, "dropout": 0.1},
    }


class AssetFixture:
    def __init__(self, root, module):
        self.module = module
        self.root = root
        self.sources = {"model.py": digest(b"synthetic source, never executed")}
        source = root / "source"
        source.mkdir()
        (source / "model.py").write_bytes(b"synthetic source, never executed")
        text = root / "assets" / "text_encoder"
        text.mkdir(parents=True)
        contents = {"config.json": b'{"model_type":"bert"}', "tokenizer_config.json": b"{}", "vocab.txt": b"[PAD]\n[UNK]\n"}
        for name, content in contents.items():
            (text / name).write_bytes(content)
        self.config = {
            "schema_version": contract.ASSET_SCHEMA, "status": "frozen",
            "family": "medclip" if module is medclip else "cxr_clip",
            "variant": "resnet50", "source_commit": module.SOURCE_COMMIT,
            "official_source_sha256": self.sources,
            "preprocessing_profile": module.PREPROCESSING_PROFILE,
            "labels": list(contract.PRIMARY_LABELS),
            "asset_root": str(root / "assets"), "source_dir": str(source),
            "text_encoder_dir": "text_encoder", "text_encoder_id": "emilyalsentzer/Bio_ClinicalBERT",
            "text_encoder_revision": "a" * 40,
            "files": {f"text_encoder/{name}": digest(content) for name, content in contents.items()},
            "prompts": {label: [label] if module is medclip else [f"No {label}", label] for label in contract.PRIMARY_LABELS},
            "probability_method": "scaled_similarity_logits" if module is medclip else "binary_prompt_softmax",
            "text_max_length": 77 if module is medclip else 256,
            "prompt_pooling": "max",
            "checkpoint_config_verified": True, "model_config": cxr_config(),
        }
        self.checkpoint = root / "synthetic.bin"
        self.checkpoint.write_bytes(b"synthetic bytes: not a serialized model")
        self.checkpoint_sha = digest(self.checkpoint.read_bytes())

    def load(self, config=None):
        return contract.load_assets(config if config is not None else self.config, family=self.config["family"], source_commit=self.module.SOURCE_COMMIT, source_hashes=self.sources, preprocessing_profile=self.module.PREPROCESSING_PROFILE, adapter_file=self.module.__file__)


class AssetContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.fixture = AssetFixture(Path(self.temp.name), medclip)

    def test_frozen_assets_are_fingerprinted_without_framework_import(self):
        with patch.dict("sys.modules", {"torch": None, "torchvision": None, "transformers": None}):
            result = self.fixture.load()
        self.assertEqual(result.text_dir.name, "text_encoder")
        self.assertIn("official/model.py", result.source_hashes)
        self.assertIn("native/adapter.py", result.source_hashes)
        self.assertIn("native/model_contract.py", result.source_hashes)
        for value in result.source_hashes.values():
            self.assertRegex(value, r"^[a-f0-9]{64}$")

    def test_safe_yaml_path_supports_relative_directories(self):
        config = copy.deepcopy(self.fixture.config)
        config["asset_root"] = "assets"
        config["source_dir"] = "source"
        path = self.fixture.root / "assets.yaml"
        path.write_text(json.dumps(config))
        self.assertEqual(self.fixture.load(path).text_dir, (self.fixture.root / "assets" / "text_encoder").resolve())

    def test_draft_wrong_commit_source_manifest_and_revision_block(self):
        for key, value in (("status", "draft"), ("source_commit", "0" * 40), ("official_source_sha256", {}), ("text_encoder_revision", "main"), ("variant", "swint"), ("labels", list(reversed(contract.PRIMARY_LABELS)))):
            with self.subTest(key=key):
                config = copy.deepcopy(self.fixture.config)
                config[key] = value
                with self.assertRaises(contract.ModelContractError):
                    self.fixture.load(config)

    def test_missing_tampered_or_unlisted_assets_block(self):
        text = self.fixture.root / "assets" / "text_encoder"
        vocab = text / "vocab.txt"
        vocab.write_bytes(b"changed")
        with self.assertRaisesRegex(contract.ModelContractError, "SHA-256"):
            self.fixture.load()
        vocab.unlink()
        with self.assertRaisesRegex(contract.ModelContractError, "inventory"):
            self.fixture.load()
        vocab.write_bytes(b"[PAD]\n[UNK]\n")
        (text / "unfrozen.py").write_text("never executed")
        with self.assertRaisesRegex(contract.ModelContractError, "inventory"):
            self.fixture.load()

    def test_traversal_and_symlink_escape_block(self):
        config = copy.deepcopy(self.fixture.config)
        config["text_encoder_dir"] = "../source"
        with self.assertRaises(contract.ModelContractError):
            self.fixture.load(config)
        text = self.fixture.root / "assets" / "text_encoder"
        (text / "outside").symlink_to(self.fixture.root / "source" / "model.py")
        with self.assertRaises(contract.ModelContractError):
            self.fixture.load()

    def test_no_checkpoint_or_dependency_load_on_invalid_assets(self):
        fixture = self.fixture
        fixture.config["status"] = "draft"
        with patch.object(medclip, "SOURCE_HASHES", fixture.sources), patch.object(medclip, "_build_runtime") as runtime:
            with self.assertRaisesRegex(contract.ModelContractError, "draft"):
                medclip.MedCLIPModel(Path("does-not-exist"), fixture.checkpoint_sha, fixture.config)
        runtime.assert_not_called()


class ModelInterfaceTests(unittest.TestCase):
    def test_both_factories_dispatch_fingerprinted_synthetic_bytes_to_stub_only(self):
        for module, cls, probabilities in ((medclip, medclip.MedCLIPModel, False), (cxr_clip, cxr_clip.CXRClipModel, True)):
            with self.subTest(module=module.__name__), tempfile.TemporaryDirectory() as temporary:
                fixture = AssetFixture(Path(temporary), module)
                row = [-2, 0, 1, 3, 4] if not probabilities else [0.2, 0.3, 0.5, 0.6, 0.8]
                calls = []
                runtime = SimpleNamespace(predict_images=lambda paths, hashes: calls.append((paths, hashes)) or [row])
                with patch.object(module, "SOURCE_HASHES", fixture.sources), patch.object(module, "_build_runtime", return_value=runtime) as build, patch.dict("sys.modules", {"torch": None, "torchvision": None, "transformers": None}):
                    model = cls(fixture.checkpoint, fixture.checkpoint_sha.upper(), fixture.config, device="cuda:2", threads=3)
                    paths = [Path("synthetic-input-never-opened.jpg")]
                    hashes = ["a" * 64]
                    self.assertEqual(model.predict_images(paths, expected_sha256=hashes), [row])
                self.assertEqual(model.labels, contract.PRIMARY_LABELS)
                self.assertEqual(model.checkpoint_sha256, fixture.checkpoint_sha)
                self.assertEqual(model.probabilities, probabilities)
                self.assertEqual(model.score_semantics, fixture.config["probability_method"])
                self.assertEqual(calls, [(paths, hashes)])
                self.assertEqual(build.call_args.args[1], b"synthetic bytes: not a serialized model")
                self.assertEqual(build.call_args.args[3:], ("cuda:2", 3))

    def test_fingerprint_mismatch_blocks_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = AssetFixture(Path(temporary), medclip)
            with patch.object(medclip, "SOURCE_HASHES", fixture.sources), patch.object(medclip, "_build_runtime") as build:
                with self.assertRaisesRegex(contract.ModelContractError, "SHA-256"):
                    medclip.MedCLIPModel(fixture.checkpoint, "f" * 64, fixture.config)
            build.assert_not_called()

    def test_device_threads_and_batch_contracts(self):
        for device in ("auto", "mps", "cuda:-1", "cuda:01", "https://example.org"):
            with self.assertRaises(contract.ModelContractError):
                contract.validate_execution(device, 4)
        for threads in (True, 0, 65, 2.5):
            with self.assertRaises(contract.ModelContractError):
                contract.validate_execution("cpu", threads)
        for paths, hashes in (([], None), ([Path("unused")], []), ([Path("unused")], ["short"])):
            with self.assertRaises(contract.ModelContractError):
                contract.validate_batch(paths, hashes)

    def test_probability_metadata_prevents_logit_probability_confusion(self):
        self.assertEqual(contract.checked_rows([[-20, 2, 3, 5, 100]], 1, probabilities=False)[0][0], -20)
        for rows in ([[0, 0, 0, 0, 2]], [[0, 0, 0, 0, float("nan")]], [[0]], []):
            with self.assertRaises(contract.ModelContractError):
                contract.checked_rows(rows, 1, probabilities=True)

    def test_prompts_and_cxr_config_cannot_silently_change_protocol(self):
        for module in (medclip, cxr_clip):
            with tempfile.TemporaryDirectory() as temporary:
                fixture = AssetFixture(Path(temporary), module)
                fixture.config["prompts"][contract.PRIMARY_LABELS[0]] = []
                with self.assertRaises(contract.ModelContractError):
                    contract.validate_prompts(fixture.config)
        config = {"model_config": cxr_config(), "checkpoint_config_verified": True, "text_max_length": 256}
        self.assertEqual(cxr_clip.validate_model_config(config)["projection_head"]["proj_dim"], 512)
        config["checkpoint_config_verified"] = False
        with self.assertRaises(contract.ModelContractError):
            cxr_clip.validate_model_config(config)


class RestrictedCheckpointTests(unittest.TestCase):
    class Tensor:
        pass

    def fake_torch(self, state=None, error=None):
        calls = []
        def load(source, **kwargs):
            calls.append(kwargs)
            self.assertEqual(source.read(), b"synthetic")
            if error:
                raise error
            return state
        return SimpleNamespace(Tensor=self.Tensor, load=load), calls

    def test_load_always_requests_weights_only_and_never_retries(self):
        framework, calls = self.fake_torch({"weight": self.Tensor()})
        state = contract.load_tensor_state(framework, b"synthetic", suffix=".bin", family="medclip")
        self.assertIn("weight", state)
        self.assertEqual(calls, [{"map_location": "cpu", "weights_only": True}])
        framework, calls = self.fake_torch(error=RuntimeError("unsupported OmegaConf object"))
        with self.assertRaisesRegex(contract.ModelContractError, "unrestricted pickle is disabled"):
            contract.load_tensor_state(framework, b"synthetic", suffix=".tar", family="cxr_clip")
        self.assertEqual(calls, [{"map_location": "cpu", "weights_only": True}])

    def test_cxr_embedded_model_config_and_context_must_match_sidecar(self):
        state = {"model": {"weight": self.Tensor()}, "config": {"model": cxr_config(), "base": {"text_max_length": 256}}}
        framework, _ = self.fake_torch(state)
        contract.load_tensor_state(framework, b"synthetic", suffix=".tar", family="cxr_clip", model_config=cxr_config(), text_max_length=256)
        with self.assertRaisesRegex(contract.ModelContractError, "text context"):
            contract.load_tensor_state(framework, b"synthetic", suffix=".tar", family="cxr_clip", model_config=cxr_config(), text_max_length=77)
        state["config"]["model"]["text_encoder"]["pooling"] = "bos"
        with self.assertRaisesRegex(contract.ModelContractError, "differs"):
            contract.load_tensor_state(framework, b"synthetic", suffix=".tar", family="cxr_clip", model_config=cxr_config(), text_max_length=256)

    def test_non_tensor_or_partial_container_rejected(self):
        for state in ({}, {"weight": "not a tensor"}, {"model": {}}, [self.Tensor()]):
            framework, _ = self.fake_torch(state)
            with self.assertRaises(contract.ModelContractError):
                contract.load_tensor_state(framework, b"synthetic", suffix=".bin", family="cxr_clip")

    def test_architecture_construction_disables_downloads_and_requires_strict_full_state(self):
        for module in (medclip, cxr_clip):
            with self.subTest(module=module.__name__):
                calls = []
                class Module:
                    def load_state_dict(self, state, *, strict):
                        calls.append(("load_state_dict", strict))
                        raise RuntimeError("intentional synthetic state mismatch")
                def resnet50(**kwargs):
                    calls.append(("resnet50", kwargs))
                    return SimpleNamespace(fc=SimpleNamespace(in_features=2048))
                nn = SimpleNamespace(Module=Module, Linear=lambda *a, **kw: object(), Parameter=lambda value: value, SyncBatchNorm=SimpleNamespace(convert_sync_batchnorm=lambda model: model))
                framework, loads = self.fake_torch({"weight": self.Tensor()})
                framework.nn = nn
                framework.tensor = lambda value, **kw: value
                framework.log = lambda value: value
                framework.float32 = "synthetic-float"
                config = {"model_config": cxr_config(), "text_max_length": 256}
                assets = contract.AssetContract(config, Path("unused"), {})
                deps = (framework, SimpleNamespace(models=SimpleNamespace(resnet50=resnet50)), lambda config: object(), SimpleNamespace(max_position_embeddings=512), None, "cpu")
                with patch.object(module, "runtime_dependencies", return_value=deps):
                    with self.assertRaisesRegex(contract.ModelContractError, "partial|random-weight"):
                        module._build_runtime(assets, b"synthetic", ".bin", "cpu", 4)
                self.assertEqual(calls, [("resnet50", {"weights": None}), ("load_state_dict", True)])
                self.assertEqual(loads, [{"map_location": "cpu", "weights_only": True}])

    def test_local_huggingface_calls_and_explicit_cuda_failure_use_stubs(self):
        calls = []
        config = SimpleNamespace(model_type="bert", hidden_size=768, num_hidden_layers=12)
        def config_load(path, **kwargs):
            calls.append(("config", path, kwargs))
            return config
        def tokenizer_load(path, **kwargs):
            calls.append(("tokenizer", path, kwargs))
            return object()
        framework = SimpleNamespace(set_num_threads=lambda n: None, device=lambda value: SimpleNamespace(type=value.split(":")[0], index=None), cuda=SimpleNamespace(is_available=lambda: False))
        transformers = SimpleNamespace(AutoConfig=SimpleNamespace(from_pretrained=config_load), AutoTokenizer=SimpleNamespace(from_pretrained=tokenizer_load), BertModel=object)
        with patch.dict("sys.modules", {"torch": framework, "torchvision": SimpleNamespace(), "transformers": transformers}):
            contract.runtime_dependencies("cpu", 4, Path("/synthetic/text"))
            with self.assertRaisesRegex(contract.ModelContractError, "CUDA device is unavailable"):
                contract.runtime_dependencies("cuda", 4, Path("/synthetic/text"))
        self.assertEqual(calls, [("config", "/synthetic/text", {"local_files_only": True, "trust_remote_code": False}), ("tokenizer", "/synthetic/text", {"local_files_only": True, "trust_remote_code": False, "use_fast": False})])


if __name__ == "__main__":
    unittest.main()
