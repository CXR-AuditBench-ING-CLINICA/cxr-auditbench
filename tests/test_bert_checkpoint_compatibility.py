import importlib.util
import unittest

from cxr_auditbench.adapters.model_contract import ModelContractError, preserve_legacy_bert_position_ids


@unittest.skipUnless(importlib.util.find_spec("torch"), "inference dependencies are optional")
class LegacyBertCheckpointTests(unittest.TestCase):
    def test_persist_only_exact_legacy_positions(self):
        import torch

        module = torch.nn.Module()
        bert = torch.nn.Module()
        bert.embeddings = module
        positions = torch.arange(8, dtype=torch.long).unsqueeze(0)
        module.register_buffer("position_ids", positions, persistent=False)
        preserve_legacy_bert_position_ids(bert, {}, "legacy.position_ids")
        self.assertNotIn("position_ids", module.state_dict())
        with self.assertRaises(ModelContractError):
            preserve_legacy_bert_position_ids(bert, {"legacy.position_ids": positions + 1},
                                             "legacy.position_ids")
        preserve_legacy_bert_position_ids(bert, {"legacy.position_ids": positions.clone()},
                                          "legacy.position_ids")
        self.assertTrue(torch.equal(module.state_dict()["position_ids"], positions))
