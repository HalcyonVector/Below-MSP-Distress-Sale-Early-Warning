"""Read-only API over the same versioned snapshots consumed by static sites."""

import json
import os
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse

from .features import HORIZONS
from .publish import SNAPSHOT_ID
from .store import digest, json_bytes


def create_app(root=None):
    root = Path(root or os.getenv("BELOW_MSP_PUBLIC", "public-data"))
    api = FastAPI(title="Below-MSP Distress Sale Early Warning", version="1.0")

    def snapshot():
        try:
            manifest = json.loads((root / "manifest.json").read_bytes())
            snapshot_id = manifest["snapshot"]
            if not SNAPSHOT_ID.fullmatch(snapshot_id):
                raise ValueError("Invalid snapshot ID")
            return manifest, root / "snapshots" / snapshot_id
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "A published data snapshot is unavailable") from None

    def select(table, limit, offset, **filters):
        manifest, directory = snapshot()
        rows = json.loads((directory / f"{table}.json").read_bytes())
        rows = [row for row in rows if all(row.get(key) == value for key, value in filters.items()
                                           if value is not None)]
        return {"snapshot": manifest["snapshot"], "as_of": manifest["as_of"], "total": len(rows),
                "offset": offset, "limit": limit, "rows": rows[offset:offset + limit]}

    @api.get("/health")
    def health():
        manifest, directory = snapshot()
        return {"snapshot": manifest["snapshot"], "as_of": manifest["as_of"],
                "latest_report_day": manifest["latest_report_day"],
                "sources": json.loads((directory / "source_health.json").read_bytes())}

    @api.get("/v1/manifest")
    def manifest():
        return snapshot()[0]

    @api.get("/v1/markets")
    def markets(day: date | None = None, state: str | None = None, commodity: str | None = None,
                market_id: str | None = None, limit: int = Query(200, ge=1, le=1000),
                offset: int = Query(0, ge=0)):
        return select("daily_markets", limit, offset, day=str(day) if day else None,
                      state=state, commodity=commodity, market_id=market_id)

    @api.get("/v1/summary")
    def summary(view: Literal["daily_crop_state", "daily_national", "season_to_date",
                             "quality_by_market"] = "daily_crop_state",
                day: date | None = None, state: str | None = None, commodity: str | None = None,
                limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0)):
        return select(view, limit, offset, day=str(day) if day else None, state=state, commodity=commodity)

    @api.get("/v1/warnings")
    def warnings(horizon: int | None = None, state: str | None = None,
                 commodity: str | None = None, limit: int = Query(200, ge=1, le=1000),
                 offset: int = Query(0, ge=0)):
        if horizon is not None and horizon not in HORIZONS:
            raise HTTPException(422, "Horizon must be 7 or 14 days")
        return select("warnings", limit, offset, horizon=horizon, state=state, commodity=commodity)

    @api.get("/v1/warning-skill")
    def warning_skill():
        return select("warning_skill", 10, 0)

    @api.get("/v1/receipts/{issued_on}")
    def receipt(issued_on: date):
        _, directory = snapshot()
        path = directory / "receipts" / f"{issued_on}.json"
        if not path.is_file():
            raise HTTPException(404, "No warning batch for this issue date")
        document = json.loads(path.read_bytes())
        if digest(json_bytes(document["batch"])) != document["sha256"]:
            raise HTTPException(503, "Warning receipt failed validation")
        return document

    @api.get("/v1/files/{name:path}")
    def download(name: str):
        manifest, directory = snapshot()
        if name not in manifest["files"]:
            raise HTTPException(404, "File is unavailable in this snapshot")
        return FileResponse(directory / name, filename=Path(name).name)

    return api
