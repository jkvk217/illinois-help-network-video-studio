# Run the studio online on Render (owner login)

The studio can run as a private web app on Render. One password lets the owner
in. Keys and the YouTube token stay on the server as environment variables.

## What the server does

- `server.py` needs `STUDIO_PASSWORD` to listen on a public address.
  Without it, the server refuses to start on `0.0.0.0`.
- Login page: `/login`. Logout: `/logout`. A login lasts 30 days per browser.
- Mutable files live on the Render disk at `/var/data` (`STUDIO_DATA_DIR`):
  `projects/`, `cache/`, `presenter/`, `watermarks/`, `config.json`,
  `state.json`, `topics.json`, `token.json`.
  On first start these are copied from a starter `config.json`, `state.json`,
  and `topics.json` in the repo.
- `requirements.txt` and the `Dockerfile` install Python packages and Linux
  FFmpeg. `sopro` (My voice cloning) is not installed on the server because it
  needs about 2 GB of packages and a 650 MB model. AI voice works.
- `render.yaml` defines the web service, a 1 GB disk, and the env vars.

## Environment variables

| Name | Required | Value |
| --- | --- | --- |
| `STUDIO_PASSWORD` | Yes | A long password you choose for `/login` |
| `GEMINI_API_KEY` | No | The Gemini key. Without it, AI drafting is off and template drafts are used |
| `YOUTUBE_TOKEN_JSON` | No (needed for upload) | The full content of `youtube/token.json` on one line |
| `YOUTUBE_CLIENT_SECRET_JSON` | No | The full content of `keys/youtube-client.json`, for the Connect YouTube flow |
| `STUDIO_DATA_DIR` | Set by `render.yaml` | `/var/data` |

The token JSON file can be read safely by the server. Do not paste it into any
other field, and do not commit it.

## Deploy steps

1. Push this repo (`jkvk217/illinois-help-network-video-studio`) to GitHub.
2. In Render: **New → Blueprint**, pick this repo, and apply `render.yaml`.
   Accept the Starter plan (about $7/month) and the 1 GB disk (about $0.25/month).
3. Enter the env vars when Render asks, or add them later on the service's
   **Environment** page:
   - `STUDIO_PASSWORD` = a long password
   - `GEMINI_API_KEY` = from `keys/gemini-key.txt`
   - `YOUTUBE_TOKEN_JSON` = the one-line content of `youtube/token.json`
4. Wait for the deploy. Open `https://<service>.onrender.com/login`, enter the
   password, and check Overview health and Schedule.
5. To sign out, open `/logout`.

## Notes

- The token refresh writes the new token to `/var/data/token.json`. If Google
  later revokes the login, update `YOUTUBE_TOKEN_JSON` with a fresh
  `youtube/token.json` from the laptop.
- The Connect YouTube button opens a browser on the server and will not work
  on Render. Connect on the laptop and paste the new token into the env var.
- Uploads from the Render server use the same YouTube quota and channel as the
  laptop. Use one at a time.
