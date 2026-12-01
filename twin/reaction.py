"""Operator-facing requests. The simulator has no connection to Rocrail."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    train: str
    action: str
    status: str


def propose(train, finding):
    if finding == "off_route":
        return Request(train, "request_stop", "awaiting_operator")
    return None


def simulate(request, *, approved):
    if not approved:
        return request
    return Request(request.train, request.action, "simulated_ack")
