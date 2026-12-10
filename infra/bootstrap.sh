#!/usr/bin/env bash
# infra/bootstrap.sh — everything the Deploy button can't create itself, plus
# carrying over the live CMS API key from Azure Key Vault (this product IS
# live on Azure today, unlike bookkeeping/nivi-scribe which were never
# deployed). Writes nothing into the repo, so there's nothing to commit
# afterwards:
#   - GitHub's sign-in to Google, the deployer account, Terraform's state bucket
#   - the WIF_PROVIDER repo variable the Deploy/Destroy workflows read
#   - planfinder-cms-api-key → Secret Manager, copied from the live Azure
#     Key Vault value (nivilabs-ocr-kv) so nobody has to re-enter it by hand
# Run once, signed in to both:
#   gcloud auth login   (Owner on nivilabs-planfinder)
#   az login            (read access to nivilabs-ocr-kv) — optional; without
#                       it the script prints the one command to set the
#                       secret by hand once you have the key value
#   gh auth login       (admin on nivilabs/marketplace-health) — optional;
#                       without it the script prints the one value to paste
#                       into GitHub
# Safe to re-run: every step skips what already exists.
set -euo pipefail

PROJECT_ID=nivilabs-planfinder
STATE_BUCKET=nivilabs-planfinder-tfstate
STATE_LOCATION=us-central1
DEPLOY_SA_NAME=github-deployer
POOL=github
PROVIDER=planfinder
GITHUB_REPO=nivilabs/marketplace-health
AZURE_VAULT=nivilabs-ocr-kv
AZURE_SECRET_NAME=planfinder-cms-api-key

DEPLOY_SA="$DEPLOY_SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"

gcloud config set project "$PROJECT_ID" >/dev/null
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')

echo "── Enabling the APIs Terraform needs to start ──"
gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com \
  cloudresourcemanager.googleapis.com serviceusage.googleapis.com storage.googleapis.com \
  secretmanager.googleapis.com run.googleapis.com artifactregistry.googleapis.com

echo "── Terraform state bucket ──"
gcloud storage buckets describe "gs://$STATE_BUCKET" >/dev/null 2>&1 \
  || gcloud storage buckets create "gs://$STATE_BUCKET" --location "$STATE_LOCATION" \
       --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update "gs://$STATE_BUCKET" --versioning >/dev/null

echo "── Deployer account (what the Deploy/Destroy buttons sign in as) ──"
gcloud iam service-accounts describe "$DEPLOY_SA" >/dev/null 2>&1 \
  || gcloud iam service-accounts create "$DEPLOY_SA_NAME" --display-name "GitHub Actions deployer"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member "serviceAccount:$DEPLOY_SA" --role roles/owner --condition None --quiet >/dev/null

echo "── GitHub → Google sign-in (Workload Identity Federation) ──"
gcloud iam workload-identity-pools describe "$POOL" --location global >/dev/null 2>&1 \
  || gcloud iam workload-identity-pools create "$POOL" --location global --display-name "GitHub Actions"
gcloud iam workload-identity-pools providers describe "$PROVIDER" --location global \
    --workload-identity-pool "$POOL" >/dev/null 2>&1 \
  || gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" \
       --location global --workload-identity-pool "$POOL" \
       --issuer-uri "https://token.actions.githubusercontent.com" \
       --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository" \
       --attribute-condition "assertion.repository=='$GITHUB_REPO'"
gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository/$GITHUB_REPO" \
  --quiet >/dev/null

echo "── GitHub repo variable WIF_PROVIDER ──"
WIF_PROVIDER="projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  gh variable set WIF_PROVIDER --repo "$GITHUB_REPO" --body "$WIF_PROVIDER"
  echo "  set"
else
  echo "  gh isn't signed in — add it by hand: GitHub repo → Settings → Secrets and"
  echo "  variables → Actions → Variables → New repository variable,"
  echo "  name WIF_PROVIDER, value:"
  echo "  $WIF_PROVIDER"
fi

echo "── planfinder-cms-api-key → Secret Manager (carried over from live Azure) ──"
if gcloud secrets describe planfinder-cms-api-key >/dev/null 2>&1; then
  echo "  already exists, leaving its value alone"
else
  KEY_VALUE=""
  if command -v az >/dev/null 2>&1 && az account show >/dev/null 2>&1; then
    KEY_VALUE=$(az keyvault secret show --vault-name "$AZURE_VAULT" --name "$AZURE_SECRET_NAME" \
      --query value -o tsv 2>/dev/null || true)
  fi
  if [ -z "$KEY_VALUE" ]; then
    echo "  WARNING: couldn't read the live key from Azure Key Vault ($AZURE_VAULT) —"
    echo "  az isn't signed in, or the secret isn't there. Create it by hand once you"
    echo "  have the value:"
    echo "  gcloud secrets create planfinder-cms-api-key --replication-policy automatic"
    echo "  printf '%s' '<THE_KEY>' | gcloud secrets versions add planfinder-cms-api-key --data-file=-"
  else
    gcloud secrets create planfinder-cms-api-key --replication-policy automatic >/dev/null
    printf '%s' "$KEY_VALUE" | gcloud secrets versions add planfinder-cms-api-key --data-file=- >/dev/null
    echo "  copied from Azure Key Vault ($AZURE_VAULT)"
  fi
fi

echo
echo "Done. Nothing to commit — press Deploy in GitHub Actions."
