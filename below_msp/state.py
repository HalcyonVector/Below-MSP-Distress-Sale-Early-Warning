"""Checkpoint private collection state without shipping raw responses publicly."""

import os
import shutil
import tempfile
from pathlib import Path

from .store import Store


def remote_state(action, path, repo_id):
    from huggingface_hub import HfApi
    from huggingface_hub.errors import RemoteEntryNotFoundError

    api = HfApi()
    info = api.repo_info(repo_id, repo_type="dataset")
    if not info.private:
        raise ValueError("The collection-state repository must be private")
    name = "state/mandi.sqlite"
    if action == "pull":
        if path.exists():
            raise ValueError("Restore requires an empty local database path")
        try:
            downloaded = api.hf_hub_download(repo_id, name, repo_type="dataset", revision=info.sha)
        except RemoteEntryNotFoundError:
            return {"restored": False, "reason": "No earlier checkpoint"}
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
        try:
            shutil.copyfile(downloaded, temporary)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return {"restored": True, "revision": info.sha}
    if not path.is_file():
        raise ValueError("No local collection database to checkpoint")
    with tempfile.TemporaryDirectory() as directory:
        backup = Path(directory) / "mandi.sqlite"
        Store(path).backup(backup)
        commit = api.upload_file(path_or_fileobj=backup, path_in_repo=name, repo_id=repo_id,
                                 repo_type="dataset", parent_commit=info.sha,
                                 commit_message="Checkpoint mandi collection state")
    return {"commit": str(commit)}
