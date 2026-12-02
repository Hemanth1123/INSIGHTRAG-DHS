# Deploy INSIGHTRAG-DHS

The repository contains a React/Vite frontend and a Python/FastAPI backend. Deploy them as **two services**; the frontend cannot serve the FastAPI API by itself.

## 1. Backend — Render

1. Visit https://dashboard.render.com/select-repo?type=blueprint (or Render **New > Blueprint**) and connect this GitHub repository.
2. Select the branch containing `render.yaml` (after merging this pull request, use `main`).
3. Review the `insight-rag-api` web service. Choose a plan appropriate for the FastEmbed/Qdrant/Pandas memory usage; a small free instance may be insufficient.
4. Set `GEMINI_API_KEY` and/or `OPENROUTER_API_KEY` in Render environment variables. Do not check API keys into GitHub.
5. Set `CORS_ORIGINS` to the **exact** HTTPS frontend URL after Vercel is deployed. Redeploy the API when it changes.
6. For durable uploaded data, configure supported external storage such as Upstash using `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN`; otherwise local `/tmp` uploads may disappear when the service restarts. Verify size limits and costs for large datasets. Optional remote Qdrant settings: `QDRANT_URL` and `QDRANT_API_KEY`.
7. Once deployed, verify `https://YOUR-RENDER-SERVICE.onrender.com/api/health` returns JSON with `status: ok`.

**Note:** The supplied backend Dockerfile imports FastEmbed and related native dependencies. Container build and memory limits have not been validated here. Inspect Render build logs if deployment fails.

## 2. Frontend — Vercel

1. Open https://vercel.com/new and import the same repository.
2. Set **Root Directory** to `frontend`, Framework Preset to **Vite**, Build Command to `npm run build`, and Output Directory to `dist`.
3. Add the environment variable `VITE_API_BASE_URL=https://YOUR-RENDER-SERVICE.onrender.com` (no trailing slash or `/api` path).
4. Deploy, then copy the generated Vercel URL into Render's `CORS_ORIGINS`, and redeploy/restart the backend.
5. Test dataset upload, EDA, conversational analysis, and streaming. The API and UI run on different origins, so CORS must be correct.

## Production cautions

- Do not place Gemini/OpenRouter/Upstash/Qdrant secret keys in Vite variables, frontend files, or source control. The frontend only needs the **public backend URL**.
- Local temporary file storage is not persistent on typical hosted instances. The current project is designed for anonymous workspaces and does not provide full user authentication; review the security model before uploading sensitive data or allowing public traffic.
- The service may need a larger memory plan for AI embeddings and analysis. API provider quotas and hosting charges can apply.
- Set explicit allowed frontend origins rather than `*` when using credentialed CORS requests.
- A successful GitHub commit does **not** create a hosting account or a live deployment. Finish service creation in your Render and Vercel accounts.
