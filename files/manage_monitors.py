#!/usr/bin/env python3
import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

from uptime_kuma_api import UptimeKumaApi, MonitorType, UptimeKumaException


def to_monitor_type(t: str) -> MonitorType:
    s = (t or "").strip().lower()
    if s in ("http", "https", "http(s)"):
        return MonitorType.HTTP
    if s == "keyword":
        return MonitorType.KEYWORD
    if s == "dns":
        return MonitorType.DNS
    if s == "docker":
        return MonitorType.DOCKER
    if s == "ping":
        return MonitorType.PING
    if s == "port":
        return MonitorType.PORT
    if s == "group":
        return MonitorType.GROUP
    # fallback
    return MonitorType.HTTP


def upsert_monitor(api: UptimeKumaApi, m: Dict[str, Any], ssl_verify: bool) -> None:
    name: str = m.get("name")
    if not name:
        raise ValueError("monitor missing 'name'")

    # Try to find existing by name
    existing = None
    for cur in api.get_monitors():
        if cur.get("name") == name:
            existing = cur
            break

    # Removal-only mode
    state = (m.get("state") or "").strip().lower()
    if state in ("remove", "absent", "deleted") or bool(m.get("remove")):
        if existing:
            monitor_id = existing.get("id") or existing.get("_id")
            if not monitor_id:
                raise UptimeKumaException("Existing monitor without id")
            api.delete_monitor(id_=monitor_id)
        return

    mt = to_monitor_type(m.get("type"))

    common_kwargs: Dict[str, Any] = {
        "type": mt,
        "name": name,
        "description": m.get("description"),
        "interval": m.get("interval", 60),
        "retryInterval": m.get("retryInterval"),
        "resendInterval": m.get("resendInterval"),
        "maxretries": m.get("maxretries", 0),
        "upsideDown": m.get("upsideDown", False),
        "notificationIDList": m.get("notificationIDList"),
        # grouping
        "parent": m.get("parent"),
        # HTTP/Keyword
        "url": m.get("url"),
        "expiryNotification": m.get("expiryNotification", False),
        "keyword": m.get("keyword"),
        # TCP port / DNS
        "hostname": m.get("hostname"),
        "port": m.get("port"),
        "dns_resolve_server": m.get("dns_resolve_server"),
        "dns_resolve_type": m.get("dns_resolve_type"),
        # Docker
        "docker_container": m.get("docker_container"),
        "docker_host": m.get("docker_host"),
    }

    # Clean None values to avoid overriding with nulls
    common_kwargs = {k: v for k, v in common_kwargs.items() if v is not None}

    # Force-recreate if requested
    if existing and bool(m.get("force")):
        monitor_id = existing.get("id") or existing.get("_id")
        if not monitor_id:
            raise UptimeKumaException("Existing monitor without id")
        api.delete_monitor(id_=monitor_id)
        existing = None

    if existing:
        monitor_id = existing.get("id") or existing.get("_id")
        if not monitor_id:
            raise UptimeKumaException("Existing monitor without id")
        api.edit_monitor(id_=monitor_id, **common_kwargs)
    else:
        api.add_monitor(**common_kwargs)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--username")
    p.add_argument("--password")
    p.add_argument("--no-verify", action="store_true", dest="no_verify")
    p.add_argument("--monitors-file", required=True)
    args = p.parse_args()

    ssl_verify = not args.no_verify
    username = args.username or os.environ.get("UPTIMEKUMA_USERNAME")
    password = args.password or os.environ.get("UPTIMEKUMA_PASSWORD")
    timeout = float(os.environ.get("UPTIMEKUMA_TIMEOUT", "120"))

    try:
        with open(args.monitors_file, "r", encoding="utf-8") as f:
            monitors: List[Dict[str, Any]] = json.load(f)
    except Exception as e:
        print(f"ERR reading monitors file: {e}", file=sys.stderr)
        sys.exit(2)

    try:
        with UptimeKumaApi(args.url, ssl_verify=ssl_verify, timeout=timeout) as api:
            if username and password:
                api.login(username, password)
            else:
                raise UptimeKumaException("Username/password required for Socket.IO API")

            for m in monitors:
                upsert_monitor(api, m, ssl_verify)
    except UptimeKumaException as e:
        print(f"ERR UptimeKuma: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
