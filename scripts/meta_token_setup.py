"""Run this ONCE on your own machine to get the Facebook Page and Instagram
values for GitHub Secrets. It turns a short-lived user token into a Page
access token that does not expire (as long as you stay a Page admin and
don't change your Facebook password).

Before running:
1. In Meta for Developers, create an app of type "Business" and add the
   "Facebook Login for Business" and "Instagram" products.
2. Open the Graph API Explorer (developers.facebook.com/tools/explorer),
   pick your app, and generate a User token with these permissions:
   pages_show_list, pages_read_engagement, pages_manage_posts,
   instagram_basic, instagram_content_publish, business_management
3. Copy that token, plus your app's App ID and App Secret (App settings > Basic).

Usage:
    python scripts/meta_token_setup.py
(it asks for the three values; nothing is saved to disk)
"""

from __future__ import annotations

import getpass

import requests

GRAPH = "https://graph.facebook.com/v21.0"


def main() -> None:
    print(__doc__)
    app_id = input("App ID: ").strip()
    app_secret = getpass.getpass("App Secret (hidden): ").strip()
    short_token = getpass.getpass("User token from Graph API Explorer (hidden): ").strip()

    long_lived = requests.get(
        f"{GRAPH}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": short_token,
        },
        timeout=30,
    ).json()
    if "access_token" not in long_lived:
        raise SystemExit(f"Could not exchange the token: {long_lived}")

    pages = requests.get(
        f"{GRAPH}/me/accounts",
        params={"access_token": long_lived["access_token"], "fields": "id,name,access_token,instagram_business_account"},
        timeout=30,
    ).json()
    if not pages.get("data"):
        raise SystemExit(f"No Facebook Pages found for this login: {pages}")

    for i, page in enumerate(pages["data"]):
        print(f"[{i}] {page['name']} (id {page['id']})")
    choice = int(input("Which Page posts the Shorts? Number: ").strip() or "0")
    page = pages["data"][choice]
    ig = (page.get("instagram_business_account") or {}).get("id")

    print("\n--- Add these as GitHub Secrets (Settings > Secrets and variables > Actions) ---\n")
    print(f"META_PAGE_ID={page['id']}")
    print(f"META_PAGE_ACCESS_TOKEN={page['access_token']}")
    if ig:
        print(f"META_IG_USER_ID={ig}")
    else:
        print("# No Instagram professional account is linked to this Page yet.")
        print("# Link one in Instagram > Settings > Account type and tools, then run this again.")
    print("\nDo not commit these anywhere. GitHub Secrets only.")


if __name__ == "__main__":
    main()
