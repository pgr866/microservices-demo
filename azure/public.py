"""Takes out of a text what says whose account it is: the answers of a session go into git, and the log of a job of GitHub is
public."""
import ipaddress
import re


def address(match):
    try:
        return match[0] if ipaddress.ip_address(match[0]).is_private else "<address>"
    except ValueError:
        return match[0]


HIDDEN = (
    (r"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b", "<identifier>"),
    (r"\b[\w.-]+\.azurecr\.io\b", "<registry>"),
    (r"\b[\w.-]+\.azmk8s\.io\b", "<API server>"),
    # The storage of the state, which is called after the number of the subscription.
    (r"\bboutique(?:state)?[0-9a-f]{8}\b", "<name>"),
    (r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", "<email>"),
    # Who has the state locked.
    (r"(Who:\s+)\S+", r"\1<somebody>"),
    (r"\baks-(\w+)-\d+-vmss0*(\w)", r"\1-\2"),
    (r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", address),
)


def public(value):
    if isinstance(value, dict):
        return {public(k): public(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [public(v) for v in value]
    if not isinstance(value, str):
        return value
    for what, instead in HIDDEN:
        value = re.sub(what, instead, value)
    return value
