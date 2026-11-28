#!/usr/bin/env bash
# Deploy Bol-Khata to Google Cloud Run (one service: React app + API).
#   PROJECT_ID=my-project ./deploy/deploy-cloud-run.sh
# First run asks you to paste the Gemini and Sarvam keys into Secret Manager.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID, e.g. PROJECT_ID=my-project $0}"
REGION="${REGION:-asia-south1}"   # Mumbai
SERVICE="${SERVICE:-bol-khata}"
cd "$(dirname "$0")/.."

gcloud config set project "$PROJECT_ID" >/dev/null
echo "Enabling APIs (once)…"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com

PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
RUNTIME_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

# Secrets: created on first run from what you paste (never from files in the repo).
for pair in "GEMINI_API_KEY:gemini-api-key" "SARVAM_API_KEY:sarvam-api-key"; do
  var="${pair%%:*}"; secret="${pair##*:}"
  if ! gcloud secrets describe "$secret" >/dev/null 2>&1; then
    read -rsp "Paste $var (input hidden): " value; echo
    printf '%s' "$value" | gcloud secrets create "$secret" --replication-policy=automatic --data-file=-
  fi
  gcloud secrets add-iam-policy-binding "$secret" --member="serviceAccount:${RUNTIME_SA}" \
    --role=roles/secretmanager.secretAccessor >/dev/null
done

echo "Building and deploying (Cloud Build uses the Dockerfile)…"
# min=max=1: SQLite is a file inside the container, so exactly one warm instance keeps
# the demo's data consistent. Data still resets if Cloud Run replaces the instance.
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --min-instances 1 \
  --max-instances 1 \
  --cpu 1 \
  --memory 512Mi \
  --timeout 60 \
  --execution-environment gen2 \
  --env-vars-file deploy/cloudrun.env.yaml \
  --set-secrets "GEMINI_API_KEY=gemini-api-key:latest,SARVAM_API_KEY=sarvam-api-key:latest"

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
echo "Live at: $URL   (health: $URL/api/health)"
