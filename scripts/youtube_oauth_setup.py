"""Run this ONCE, locally, on your own machine (not in CI) to mint a refresh
token for the unattended uploader. Opens a browser for you to sign in and
grant upload access, then prints the refresh token to copy into GitHub
Secrets as YOUTUBE_REFRESH_TOKEN.

BEFORE running: in Google Cloud Console > Google Auth Platform > Audience,
set Publishing status to "In production". If the app is left in "Testing",
Google expires this refresh token after 7 days and every upload after that
fails. You will see a "Google hasn't verified this app" screen when you sign
in; click Advanced > Go to (your app). That is expected for a private tool.

Sign in with the Google account that owns the Tech Yatra YouTube channel, and
pick the channel (not a personal profile) if Google asks.

Usage:
    python scripts/youtube_oauth_setup.py path/to/client_secret.json
"""

from __future__ import annotations

import sys

SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    # Comments: the first comment under each new video (engine/first_comment.py).
    "https://www.googleapis.com/auth/youtube.force-ssl",
    # Read-only analytics for the weekly channel report.
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)

    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(sys.argv[1], scopes=list(SCOPES))
    credentials = flow.run_local_server(port=8080, access_type="offline", prompt="consent")

    print("\n--- Success. Add these as GitHub Secrets in your repo: ---\n")
    print(f"YOUTUBE_CLIENT_ID={credentials.client_id}")
    print(f"YOUTUBE_CLIENT_SECRET={credentials.client_secret}")
    print(f"YOUTUBE_REFRESH_TOKEN={credentials.refresh_token}")
    print("\nDo not commit these anywhere. GitHub Secrets only.")


if __name__ == "__main__":
    main()
