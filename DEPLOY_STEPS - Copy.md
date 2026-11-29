# Deploy MoleculeInsight

## 1. Prepare the repository

1. Extract MoleculeInsight_Deploy.zip into a separate folder.
2. Sign in to https://github.com/ and create a repository named moleculeinsight.
3. Choose Public if you want the source publicly visible. Initialize with a README.
4. Open the repository and choose Add file, Upload files.
5. Open the extracted deployment folder. Upload its CONTENTS, preserving folders.
   Do not upload the ZIP or an enclosing project folder.
6. Commit the files to the main branch.

At the repository's top level, confirm cloud_app.py, app.py, requirements.txt
and packages.txt are visible. Confirm assets/report_template.xlsx and the
examples/ files are present.

This deployment package excludes your virtual environment, local database and
credentials. Keep those local. Existing local installation files do not need
to be replaced for this deployment workflow.

## 2. Create the Streamlit app

1. Open https://share.streamlit.io/ and sign in with GitHub.
2. Click Create app and choose the option for an existing app.
3. Select your repository.
4. Set Branch to main, or the actual branch holding your files.
5. Set Main file path to cloud_app.py.
6. Open Advanced settings and select Python 3.12.
7. Choose an available application URL, if desired.
8. Save and deploy. Watch the build logs while dependencies install.

An app URL is assigned after successful deployment. Installation can take
longer for this app because its prediction engine includes PyTorch and Chemprop.
A successful build is followed by runtime tests below.

## 3. Verify the public app

1. Open the resulting link in a fresh/incognito browser.
2. Open Diagnostics and run the model self-test.
3. Open Analyze, choose Offline reference, enter Aspirin, preview and analyze.
4. Confirm actual model endpoint values appear.
5. Run Test live PubChem lookup in Diagnostics.
6. If it succeeds, analyze one compound by name or CID.
7. Compare Aspirin and Curcumin and download the Excel report.
8. Open another incognito session and confirm it has an empty workspace.

Download reports before closing the session. Keep the local app available for
your presentation while the new host is being verified.

## 4. Optional language-model planner

The command-based assistant is available without an API key. For a language
model planner, use the app's Advanced settings or Secrets settings.

OPENAI_API_KEY = "your-api-key"
OPENAI_MODEL = "your-enabled-model"

Enter these as root-level TOML keys, with quoted values. The model must support
Responses API strict function calling. Test one request after configuring it.
Store the real key only in the host's secrets panel.

## 5. If deployment fails

- Missing app file — verify cloud_app.py is at repository root and use that path.
- Missing report template — upload assets/report_template.xlsx with its folder.
- Python/package incompatibility — confirm Python 3.12 in Advanced settings.
- Dependency installation failure — copy the actual error from the build logs.
- PubChem timeout — test direct SMILES or Offline reference while investigating
  host-to-PubChem connectivity.
- Resource-limit error during model loading — capture the runtime log. Use a
  Docker-capable host with enough RAM if the free host cannot accommodate the
  measured workload.

The shared host's available capacity and real deployment behavior need
verification. The package has no account login or durable cross-device history.

## Alternative Docker deployment

Create a Hugging Face Docker Space if your account is eligible. Current docs
require a paid plan for new Docker Spaces. Upload the same deployment contents.
The included README metadata points to port 8501 and the Dockerfile exposes it.

The container uses UID 1000 and public mode. Runtime model inference, PubChem
access and downloads still require checks after the container starts.

## Move on to the academic report

Retain the successful public URL, screenshots, an Excel report and the real test
outputs. Describe the implemented local-command planner and any configured
language-model planner separately. Cite RDKit, PubChem and ADMET-AI. Functional
checks and predictive accuracy are separate evaluation categories.
