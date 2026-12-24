# WorkTwin on Railway

The hosted mode is a password-protected simulation for one operator. Use only synthetic data. Hosting can incur charges. Confirm the workspace, plan and resource limits before provisioning. Native and Compose launchers are for local use only.

## Provisioning

1. Create one Railway service from the root of `ImAditya77/WorkTwin_AI` on `main`. Use one replica. The [Railway configuration](../railway.json) selects the Dockerfile and runs `python -m scripts.cloud`. Avoid automatic deployments during operator reviews.
2. Attach a fresh [persistent volume](https://docs.railway.com/volumes/reference) at `/opt/worktwin/artifacts`. Never upload a local workspace, recordings, live approvals or credentials. If a root-owned volume blocks writes, set `RAILWAY_RUN_UID=0`. The entrypoint assigns ownership of the mount directory and drops to UID and GID 10001 before opening network sockets or starting Chromium.
3. Generate one Railway domain, set `PORT=8080` and target that port. Do not publish ports 8000 or 8001 or add a TCP proxy. The [Railway domain variable](https://docs.railway.com/variables/reference) must match the browser hostname. The app expects the [Railway HTTPS edge](https://docs.railway.com/networking/public-networking/specs-and-limits) and rejects other hosts and protocols.
4. Set `WORKTWIN_PASSWORD` as a service secret using a password manager. Generate a random 32-character ASCII password without spaces. Do not put it in Git, logs, chat or a URL. Leave model variables unset for rules-only processing. Apply all changes together and wait for the [health check](https://docs.railway.com/deployments/healthchecks). Startup fails if the domain, volume or password is missing.
5. Open the generated HTTPS URL in a private browser window. Use username `operator` and the service password. Close all private windows after use to clear cached Basic credentials. Rotate the service password and redeploy to revoke access.

## Acceptance checks

- In a fresh session, only `/healthz` should return a public success response. The dashboard, `/api/studio`, samples, audit reports and `/ledger/` require sign-in.
- Open Demonstrations and select the scripted sample. Review a draft and approve it only when satisfied. Desktop capture and the local Qwen launcher are native features. The cloud service runs headless and does not inherit local AI settings.
- Preview a new synthetic invoice. Before authorizing submission, inspect the hosted ledger and confirm no record was saved. Test rejection first. For an approved test, verify exactly one matching record, then download the audit. Close open reviews before restarting.
- After a restart, confirm the workflow library, history and ledger persist. Back up the volume before upgrades. If the state is missing, stop and verify the mount before approving another submission.

## Recovery

After an interrupted deployment, inspect paused runs. A dispatched record can only be reconciled using read-only verification. Do not resubmit while the outcome is unknown. Roll back to a **cloud-capable** build using the same volume. Do not route public traffic to a local-only build. If necessary, remove the public domain and preserve the volume for inspection.
