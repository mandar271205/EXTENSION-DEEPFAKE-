from dataclasses import dataclass


@dataclass
class Contact:
    id: int
    name: str
    handle: str
    platform: str
    enrolled_at: str


@dataclass
class ScanLog:
    id: int
    scan_type: str
    platform: str | None
    status: str
    score: float
    label: str | None
    model_version: str | None
    request_id: str
    created_at: str
