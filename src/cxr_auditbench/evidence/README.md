# Evidence

This layer will implement the validation and storage of manifests, standard predictions and evidence objects. The initial contracts are in ** schemas/**.

The new executions use the company-run-0.4.0 contract defined by inference.py, with explicit recovery policy, original image inventory and maximum memory of proceso/GPU when the runtime reports it. The analyzer retains compatibility with 0.1.0 - 0.3.0 manifests. Its snapshots, artifacts and hashes are described in docs/ENGINEERING_RUN.md. The general schemas / are still erators and are not presented as validators already applied to this engineering contract.

Each result must link to the configuration, versions, available hashes, metric, uncertainty interval, sample support, interpretation and artifacts. The storage routes will be configurable and the local data will not be incorporated into Git.
