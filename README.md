---
title: MoleculeInsight
emoji: 🧬
colorFrom: blue
colorTo: green
sdk: docker
app_port: 8501
---

# MoleculeInsight

Molecular screening with RDKit descriptors, pre-trained ADMET-AI estimates,
comparison charts and traceable reports.

## Recommended first deployment

Use Streamlit Community Cloud with Python 3.12 and cloud_app.py as the main file.
See DEPLOY_STEPS.md for the complete browser-based workflow.

The cloud entry point enables session-isolated workspaces and limits numerical
library threading. CPU PyTorch is explicitly pinned for cloud installation.
The package includes its Excel template under assets/.

## Scope

The app supports accepted organic small molecules using a live PubChem lookup,
direct SMILES input or bundled reference examples. PubChem access must be tested
on the actual host. RDKit and ADMET-AI execute on the server.

The default assistant uses supported local commands. Configure the optional
OPENAI_API_KEY and OPENAI_MODEL through the host's secrets settings to enable
language-model planning.

Results are model estimates for preliminary research screening. The application
does not include independent experimental validation of the pretrained model.

## Session history

Public mode isolates each browser session with a random workspace identifier.
Closing a session can make that session's history inaccessible. Local server
files are not a guaranteed durable storage service. Download report bundles
for retention. Account-based or cross-device recovery requires further work.

## Docker option

The Dockerfile runs Streamlit on 8501, matching app_port above. A Docker image
build and real hosting acceptance must be verified on the chosen host.

Current Hugging Face documentation requires a paid plan to create a Docker Space.
Check account eligibility and pricing before choosing that option.

## Sources

https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy

https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies

https://huggingface.co/docs/hub/spaces-sdks-docker

https://huggingface.co/docs/hub/spaces-overview

https://github.com/swansonk14/admet_ai

https://www.rdkit.org/docs/
