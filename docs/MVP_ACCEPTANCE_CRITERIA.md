# MVP acceptance rates

Source: Technical specification, Appendix C, 22 page. Contract thresholds, inventories and SHA256 come from an independent review. Inventories and evidence values are reviewed in each package according to their scope and applicability.

| Gate | Engineering criterion | Evidence required |
| --- | --- | --- |
| C01 | 100 % de DOI primarios verificados | Expected inventory and DOI registration by modelo/dataset, with verifiable warning. |
| C02 | 100% of downloadable checkpoints with SHA256 | Inventory and hash calculated on each expected file. |
| C03 | 100% of the complete external lineage | Each external statement links evidence at the checkpoint level and releases, excluding UNKNOWN. N/A explicit when the package lacks external statements. |
| C04 | 100% reproduction in frozen random sample | IDs aprobados, digest de la fuente esperada y replay coincidente. |
| C05 | All unit tests of primary metrics pass | Accurate inventory and execution report. |
| C06 | 100% of complete critical artifacts | Contractual inventory and SHA256 of each file. |
| C07 | Mandatory investigation if RPD exceeds tolerance | Measurement, prospective tolerance and research evidence when applied. |
| C08 | Evidence for all PASS/WARN/FAIL | Inventory of verifiable decisions and links. |
| C09 | New version for post-result changes | Identity of the previous protocol set out in the approved contract, comparison of hashes and updated version if changed. The first version declares both fields of the predecessor as null and void. |

```bash
python scripts/verify_mvp_acceptance.py --help
```

`tests/test_mvp_acceptance.py` includes clean contract and independent mutations. The verifier checks the integrity and consistency of the package provided. External attacks, sample randomization, historical authenticity and scientific approval require revision of its sources. The current state is synthetic verification of the gate engineering. The confirmatory execution remains closed.
