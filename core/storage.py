import base64
import json
import os
import pickle
import requests
import streamlit as st

UPLOAD_DIR = "data/uploads"
MODEL_DIR = "artifacts/models"
LOG_DIR = "data/logs"
PREDICTIONS_LOG_PATH = f"{LOG_DIR}/predictions_log.json"
ACCUMULATOR_LOG_PATH = f"{LOG_DIR}/accumulator_log.json"


def _github_cfg():
    secrets = st.secrets
    token = secrets.get("GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    repo = secrets.get("GITHUB_REPO") or os.getenv("GITHUB_REPO")
    branch = secrets.get("GITHUB_BRANCH", "main") or os.getenv("GITHUB_BRANCH", "main")
    if not token or not repo:
        return None
    return token, repo, branch


def _headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def save_bytes_to_github(path: str, content: bytes, message: str) -> tuple[bool, str]:
    cfg = _github_cfg()
    if not cfg:
        return False, "GITHUB_TOKEN or GITHUB_REPO is missing in Secrets."

    token, repo, branch = cfg
    url = f"https://api.github.com/repos/{repo}/contents/{path.lstrip('/')}"
    headers = _headers(token)

    sha = None
    r_get = requests.get(url, headers=headers, params={"ref": branch}, timeout=20)
    if r_get.status_code == 200:
        sha = r_get.json().get("sha")

    payload = {
        "message": message,
        "content": base64.b64encode(content).decode("ascii"),
        "branch": branch,
    }
    if sha:
        payload["sha"] = sha

    r_put = requests.put(url, headers=headers, data=json.dumps(payload), timeout=30)
    if r_put.status_code in (200, 201):
        return True, f"Saved to GitHub: {path}"
    return False, f"GitHub API error ({r_put.status_code}): {r_put.text[:200]}"


def list_github_dir(dir_path: str) -> list[dict]:
    cfg = _github_cfg()
    if not cfg:
        return []
    token, repo, branch = cfg
    url = f"https://api.github.com/repos/{repo}/contents/{dir_path.strip('/')}"
    r = requests.get(url, headers=_headers(token), params={"ref": branch}, timeout=20)
    if r.status_code != 200:
        return []
    data = r.json()
    return data if isinstance(data, list) else []


def download_github_bytes(path: str) -> bytes | None:
    cfg = _github_cfg()
    if not cfg:
        return None
    token, repo, branch = cfg
    url = f"https://api.github.com/repos/{repo}/contents/{path.lstrip('/')}"
    r = requests.get(url, headers=_headers(token), params={"ref": branch}, timeout=20)
    if r.status_code != 200:
        return None
    body = r.json()
    b64 = body.get("content", "")
    if not b64:
        return None
    try:
        return base64.b64decode(b64.replace("\n", ""))
    except Exception:
        return None


def _safe_name(name: str) -> str:
    return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in name)


def persist_uploaded_csv(league_name: str, csv_bytes: bytes):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    safe = _safe_name(league_name)
    rel_path = f"{UPLOAD_DIR}/{safe}.csv"
    with open(rel_path, "wb") as f:
        f.write(csv_bytes)
    return save_bytes_to_github(rel_path, csv_bytes, f"chore: upload dataset for {league_name}")


def persist_trained_bundle(league_name: str, bundle: dict):
    os.makedirs(MODEL_DIR, exist_ok=True)
    safe = _safe_name(league_name)
    rel_path = f"{MODEL_DIR}/{safe}.pkl"
    raw = pickle.dumps(bundle, protocol=pickle.HIGHEST_PROTOCOL)
    with open(rel_path, "wb") as f:
        f.write(raw)
    return save_bytes_to_github(rel_path, raw, f"chore: save trained bundle for {league_name}")


def restore_predictions_log() -> list[dict]:
    raw = download_github_bytes(PREDICTIONS_LOG_PATH)
    if not raw:
        return []
    try:
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def restore_state_from_github(load_csv_bytes_fn):
    st.session_state.setdefault("leagues", {})
    st.session_state.setdefault("trained", {})

    if not st.session_state["leagues"]:
        for item in list_github_dir(UPLOAD_DIR):
            if item.get("type") == "file" and item.get("name", "").endswith(".csv"):
                raw = download_github_bytes(item["path"])
                if raw:
                    league_name = item["name"][:-4]
                    try:
                        df = load_csv_bytes_fn(raw, item["name"])
                        st.session_state["leagues"][league_name] = {"df": df}
                    except Exception:
                        pass

    if not st.session_state["trained"]:
        for item in list_github_dir(MODEL_DIR):
            if item.get("type") == "file" and item.get("name", "").endswith(".pkl"):
                raw = download_github_bytes(item["path"])
                if raw:
                    league_name = item["name"][:-4]
                    try:
                        st.session_state["trained"][league_name] = pickle.loads(raw)
                    except Exception:
                        pass

    if "predictions_log" not in st.session_state:
        st.session_state["predictions_log"] = restore_predictions_log()


def persist_predictions_log(records: list[dict]):
    os.makedirs(LOG_DIR, exist_ok=True)
    raw = json.dumps(records, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    with open(PREDICTIONS_LOG_PATH, "wb") as f:
        f.write(raw)
    return save_bytes_to_github(
        PREDICTIONS_LOG_PATH,
        raw,
        "chore: sync predictions log",
    )
