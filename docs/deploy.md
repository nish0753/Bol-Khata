# Deploying Bol-Khata

Bol-Khata runs as **one container**: FastAPI serves the API under `/api` and the
built React app on every other path. The same image runs locally with Docker
Compose and on Google Cloud Run.

## Run the production image locally

```bash
docker compose up --build
# open http://localhost:8080
```

- Keys are read from `backend/.env`. Use `KEY=value` lines with no spaces
  around `=`, because Compose does not trim them.
- Customers, entries and cached voice audio are kept in the `bolkhata-data`
  Docker volume. To reset to the sample data, run `docker compose down -v`.

## Deploy to Cloud Run

Prerequisites: the `gcloud` CLI, logged in (`gcloud auth login`), and a
Google Cloud project with billing enabled.

```bash
PROJECT_ID=your-project-id ./deploy/deploy-cloud-run.sh
```

The script:

1. Enables Cloud Run, Cloud Build, Artifact Registry and Secret Manager.
2. On the first run, asks you to paste `GEMINI_API_KEY` and `SARVAM_API_KEY`.
   They are stored in Secret Manager and never in the image or the repo.
3. Builds the `Dockerfile` with Cloud Build and deploys the service
   `bol-khata` to `asia-south1` (Mumbai) with a public HTTPS URL.

Non-secret settings (model, language, voice, Sarvam budget) are in
`deploy/cloudrun.env.yaml`. To redeploy after a change, run the same
command again.

To update a key, run:

```bash
printf '%s' 'NEW_KEY' | gcloud secrets versions add gemini-api-key --data-file=-
```

Then redeploy.

## Things to know

- **Data is not permanent on Cloud Run.** SQLite lives inside the container.
  The service runs exactly one always-on instance (min = max = 1), so data
  persists while that instance lives. It resets to the 5 sample customers
  if Cloud Run replaces the instance, for example on a redeploy or
  maintenance. For real shops, move storage to Cloud SQL or Firestore.
- **The always-on instance costs money** even when idle, roughly the price of
  one small VM. Run `gcloud run services update bol-khata --region
  asia-south1 --min-instances 0` after the demo. The first request will
  then take a few seconds to start.
- **The Sarvam budget counter** also lives in the container, so it resets
  with the data. That's why the Cloud Run cap (`SARVAM_CHAR_BUDGET`) is set
  lower than the local one.
- **The microphone needs HTTPS.** The Cloud Run URL is HTTPS. Opening the
  local dev server from a phone over `http://192.168…` will not get mic
  access; use the Cloud Run URL to test on a phone.
