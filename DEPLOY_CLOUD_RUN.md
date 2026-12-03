# Hosted pilot on Google Cloud Run

For a few weeks with a small group of researchers. Cloud Run runs the server only while someone is using it, so a small pilot should fit inside the monthly free allowance. **It needs a Google account with billing enabled (a card).** Nothing here has been run on a real Cloud Run service yet (no deployment has been tried yet); treat the first deployment as the test.

## What it costs, honestly
- This tool starts analyses in the background after answering the request, so it needs **"CPU always allocated"** (`--no-cpu-throttling`). With the default setting CPU is throttled between requests and background analyses would crawl.
- Free allowance with that setting (per billing account, per month, us-central1 prices): **240,000 vCPU-seconds and 450,000 GiB-seconds**. At 2 vCPU and 2 GiB that is about **33 hours of running time a month** (the vCPU allowance runs out first). An instance keeps running for a while after the last request, so count a visit as a few extra minutes.
- Beyond the free allowance: $0.000018 per vCPU-second and $0.000002 per GiB-second. **Worst case, one instance left busy all month: about $100.** The settings below (`--max-instances 1`) make that the ceiling, and a budget alert tells you early. A budget alert does not stop the spending by itself.
- us-central1 is chosen because the free allowance is calculated at its prices; the tool works fine from South Africa (a little slower to load). Google also has a Johannesburg region (africa-south1), which uses the free allowance up faster.

## Steps (all in the browser, nothing to install)
1. Make a Google Cloud project at https://console.cloud.google.com and enable billing on it.
2. **Set a budget alert first:** Billing > Budgets and alerts > create a budget of $5 with alerts at 50% and 100%.
3. Open **Cloud Shell** (the `>_` button at the top right). Upload the zip with the three-dots menu (Upload) and unpack it:
   ```
   unzip epimodelstudio_m*.zip -d epimodelstudio && cd epimodelstudio
   ```
4. Deploy (it builds the Dockerfile in the cloud; the first time it asks to enable a few services, answer `y`):
   ```
   gcloud run deploy epimodelstudio --source . --region us-central1 \
     --cpu 2 --memory 2Gi --no-cpu-throttling \
     --min-instances 0 --max-instances 1 \
     --concurrency 20 --timeout 900 \
     --allow-unauthenticated
   ```
5. It prints a URL like `https://epimodelstudio-xxxxx.us-central1.run.app`. Send that to the researchers. The first visit after a quiet period takes up to a minute while the instance starts.

## While it runs
- **The address is public** to anyone who has the link; there are no accounts. Each person is limited to 30 analyses an hour (counted by their address behind Google's proxy). Do not post the link publicly.
- **Saved projects live in each person's browser, for this exact address.** If you ever redeploy to a different address they will not appear: ask researchers to File > Export project first. Results are not kept: the server's disk is temporary and is cleared when the instance restarts, so researchers should download their reports when they finish.
- **Only one instance** runs (`--max-instances 1`) because jobs and their files are kept on that instance. This also caps the cost. If several researchers run big analyses at once they queue (two at a time).
- No PDF reports: the image does not include LaTeX. The HTML report, the `.tex` source and a bundle for compiling elsewhere are provided.

## Updating or stopping
- New version: upload the new zip and run the same `gcloud run deploy ...` command again.
- Stop paying and stop access completely: `gcloud run services delete epimodelstudio --region us-central1`.
- See usage: Cloud Run > epimodelstudio > Metrics, and Billing > Reports.
