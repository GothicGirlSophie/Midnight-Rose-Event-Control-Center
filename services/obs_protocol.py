"""Small JSON helpers for OBS WebSocket RPC v1 (WebSocket 5.x)."""
import base64
import hashlib
import math


def authentication(password, salt, challenge):
    def digest(value):
        return base64.b64encode(hashlib.sha256(value.encode("utf-8")).digest()).decode("ascii")
    return digest(digest(password + salt) + challenge)


INPUT_EVENTS = 1 << 3
VOLUME_METERS = 1 << 16


def identify(hello, password, subscriptions=0):
    if hello.get("op") != 0 or hello["d"].get("rpcVersion", 0) < 1:
        raise ValueError("OBS WebSocket 5.x / RPC 1 erforderlich.")
    data = {"rpcVersion": 1, "eventSubscriptions": subscriptions}
    auth = hello["d"].get("authentication")
    if auth:
        data["authentication"] = authentication(password, auth["salt"], auth["challenge"])
    return {"op": 1, "d": data}


def batch(request_id, requests):
    return {"op": 8, "d": {"requestId": request_id, "haltOnFailure": False,
                            "executionType": 0, "requests": [
        {"requestType": name, "requestData": data} for name, data in requests]}}


def result_data(result):
    if not result.get("requestStatus", {}).get("result"):
        raise ValueError(f"{result.get('requestType', 'OBS')}: "
                         f"Code {result.get('requestStatus', {}).get('code', '?')}")
    return result.get("responseData", {})


def db_from_mul(value):
    value = float(value)
    return 20 * math.log10(value) if value > 0 else -math.inf

def meter_peaks(event):
    """Extract the greatest reported peak multiplier across each input's channels.
    OBS sends [magnitude, peak, input peak] per channel, not dB.
    Invalid/missing samples are omitted, not represented as silence.
    """
    peaks = {}
    if not isinstance(event, dict):
        return peaks
    inputs = event.get("inputs", [])
    if not isinstance(inputs, list):
        return peaks
    for entry in inputs:
        if not isinstance(entry, dict):
            continue
        name, channels = entry.get("inputName"), entry.get("inputLevelsMul")
        if not isinstance(name, str) or not name or not isinstance(channels, list):
            continue
        values = []
        for channel in channels:
            if not isinstance(channel, list) or len(channel) < 2:
                continue
            value = channel[1]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if math.isfinite(value) and value >= 0:
                    values.append(value)
        if values:
            peaks[name] = db_from_mul(max(values))
    return peaks


def meter_display(db):
    """Convert genuine dBFS samples to bar percentage and a readable label."""
    if db is None or math.isnan(db) or db == math.inf:
        return 0, "—"
    if db == -math.inf:
        return 0, "−∞ dBFS"
    return round(max(0, min(100, (db + 60) / 60 * 100))), f"{db:.1f} dBFS"
