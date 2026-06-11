"""Faz upload dos cortes para o YouTube via Data API v3 (OAuth)."""

from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .config import ROOT

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_FILE = ROOT / "token.json"
CLIENT_SECRETS = ROOT / "client_secrets.json"


def _get_service():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def upload(video_file: Path, cut: dict, source: dict, cfg: dict) -> str:
    up = cfg["upload"]
    title = up["title_template"].format(cut_title=cut["title"], source_title=source["title"])
    description = up["description_template"].format(
        source_url=source["url"], cut_reason=cut["reason"], source_title=source["title"]
    )

    service = _get_service()
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": up.get("tags", []),
            "categoryId": up.get("category_id", "22"),
        },
        "status": {"privacyStatus": up.get("privacy", "private")},
    }
    media = MediaFileUpload(str(video_file), chunksize=-1, resumable=True)
    request = service.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]
