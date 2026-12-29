"""Create a redacted review plan from saved field metadata. Never contacts a browser."""
from dataclasses import fields
import argparse
import json
from pathlib import Path
import re
from field_mapper import FieldInfo, load_profile, map_field

TEXT_KEYS = [f.name for f in fields(FieldInfo) if f.name not in {"options", "index"}]
SENSITIVE = re.compile(
    r"password|passcode|verification|captcha|one.time|otp|private.key|security.code|"
    r"card.number|social.security|identity.number|身份证|密码|银行卡|验证码|护照|同意|授权",
    re.I,
)


def review(items, profile, threshold=0.90):
    """Return reasons and keys only. Neither input field values nor profile text leave here."""
    if not isinstance(items, list) or not isinstance(profile, dict):
        raise ValueError("Expected a field list and a profile object")
    if not 0 <= threshold <= 1:
        raise ValueError("Threshold outside [0, 1]")
    plan = []
    for i, row in enumerate(items):
        if not isinstance(row, dict):
            raise ValueError("Field metadata must be an object")
        data = {k: str(row.get(k) if row.get(k) is not None else "") for k in TEXT_KEYS}
        data["tag"] = data["tag"].strip().lower() or "input"
        data["input_type"] = data["input_type"].strip().lower() or "text"
        info = FieldInfo(index=i, options=row.get("options"), **data)
        direct = " ".join(data[k] for k in TEXT_KEYS if k not in {"value", "nearby_text"})
        blocked = (
            info.tag not in {"input", "textarea", "select"} or
            info.input_type not in {"text", "email", "tel", "url", "search", "select-one", "textarea"} or
            info.role.lower() in {"button", "checkbox", "switch", "radio"} or
            any(row.get(k) for k in ("disabled", "readonly", "hidden", "multiple"))
        )
        entry = {"index": i, "action": "skip", "key": None, "score": 0}
        if blocked or SENSITIVE.search(direct):
            entry["reason"] = "protected_control"
        elif info.value.strip():
            entry["reason"] = "existing_value"
        else:
            match = map_field(info, profile, threshold)
            entry.update(action="review" if match.needs_confirmation else "suggest",
                         key=match.profile_key, score=round(match.confidence, 2), reason=match.reason)
        plan.append(entry)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fields", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--threshold", default=0.90, type=float)
    args = parser.parse_args()
    try:
        rows = json.loads(args.fields.read_text("utf-8-sig"))
        print(json.dumps(review(rows, load_profile(args.profile), args.threshold), indent=2))
    except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
        parser.error("Check file access, JSON schema and threshold (" + type(error).__name__ + ")")


if __name__ == "__main__":
    main()
