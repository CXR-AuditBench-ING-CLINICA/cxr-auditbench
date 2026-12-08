# Data, weights and results management

## Repository rule

Git contains code, documentation, schemas and published metadata. It does not contain X-rays, patient files, credentials, private service responses, large model weights or predictions that may be subject to restrictions.

## Local location

Local routes are configured outside the repository or by a .env file ignored by Git. .env.example can document variable names, never real values. Local folders data /, checkpoints /, runs /, outputs /, predictions / and artifacts / are ignored by Git.

## Identificadores y artefactos

- Do not register names, history numbers, birth dates or direct identifiers.
- Use a stable pseudonym identifier only when authorized and necessary to match observations.
- Before publishing, review predictions, logs, saliency maps and examples to rule out identifiable information.
- A hash helps to check identity and integrity; it does not by itself make a sensitive file publicable.

## Acceso y licencias

The public availability of an article or checkpoint does not imply permission to redistribute weights or images. Each registry must document license and access conditions separately. Do not download or redistribute restricted material as part of the creation of the repository.

## Liberation

Before publishing a version or artifact, check licences, use agreements, institutional conditions and lack of sensitive information. Share only the code and the results that are authorised to be published.
