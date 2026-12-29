"""Rule-based semantic mapping from web form fields to a local resume profile."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


@dataclass(slots=True)
class FieldInfo:
    index: int
    tag: str
    input_type: str
    role: str
    name: str
    element_id: str
    label: str
    placeholder: str
    aria_label: str
    nearby_text: str
    value: str = ""
    options: list[dict[str, str]] | None = None


@dataclass(slots=True)
class MatchResult:
    profile_key: str | None
    value: Any
    confidence: float
    reason: str
    needs_confirmation: bool


@dataclass(frozen=True, slots=True)
class Rule:
    key: str
    patterns: tuple[str, ...]
    getter: Callable[[dict[str, Any]], Any]
    negative_patterns: tuple[str, ...] = ()


def load_profile(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _personal(key: str) -> Callable[[dict[str, Any]], Any]:
    return lambda profile: profile.get("personal", {}).get(key)


def _experience_summary(profile: dict[str, Any]) -> str | None:
    blocks: list[str] = []
    for item in profile.get("internships", []):
        header = "｜".join(
            part for part in (item.get("company"), item.get("title")) if part
        )
        dates = "-".join(
            part for part in (item.get("start_date"), item.get("end_date")) if part
        )
        lines = [f"{header}｜{dates}" if dates else header]
        lines.extend(f"- {line}" for line in item.get("description", []) if line)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) or None


def _education_summary(profile: dict[str, Any]) -> str | None:
    blocks: list[str] = []
    for item in profile.get("education", []):
        values = [
            item.get("school"),
            item.get("degree"),
            item.get("major"),
            item.get("start_date"),
            item.get("end_date"),
        ]
        text = "｜".join(str(value) for value in values if value)
        if text:
            blocks.append(text)
    return "\n".join(blocks) or None


def _first_education(key: str) -> Callable[[dict[str, Any]], Any]:
    return lambda profile: (profile.get("education") or [{}])[0].get(key)


def _first_experience(key: str) -> Callable[[dict[str, Any]], Any]:
    return lambda profile: (profile.get("internships") or [{}])[0].get(key)


def _first_experience_description(profile: dict[str, Any]) -> str | None:
    item = (profile.get("internships") or [{}])[0]
    return "\n".join(item.get("description", [])) or None


def _language_names(profile: dict[str, Any]) -> str | None:
    values = [item.get("language") for item in profile.get("languages", []) if item.get("language")]
    return "、".join(values) or None


def _language_levels(profile: dict[str, Any]) -> str | None:
    values = [
        f"{item.get('language')}：{item.get('level')}"
        for item in profile.get("languages", [])
        if item.get("language") and item.get("level")
    ]
    return "；".join(values) or None


RULES: tuple[Rule, ...] = (
    Rule(
        "personal.full_name",
        (r"姓名", r"full[ _-]*name", r"candidate[ _-]*name", r"legal[ _-]*name", r"^name$"),
        _personal("full_name"),
        (r"公司|学校|紧急联系人|推荐人|联系人", r"company|employer|school|university|contact|referrer"),
    ),
    Rule("personal.first_name", (r"^名$", r"first[ _-]*name", r"given[ _-]*name"), _personal("first_name")),
    Rule("personal.last_name", (r"姓(?!名)", r"last[ _-]*name", r"family[ _-]*name", r"surname"), _personal("last_name")),
    Rule("personal.email", (r"邮箱", r"电子邮件", r"e[ _-]?mail"), _personal("email")),
    Rule("personal.phone", (r"手机", r"联系电话", r"电话号码", r"(?<![a-z])phone", r"mobile", r"\btel\b"), _personal("phone")),
    Rule("personal.current_city", (r"现居", r"当前城市", r"current[ _-]*(city|location)"), _personal("current_city")),
    Rule("education.summary", (r"教育经历", r"教育背景", r"education(al)?[ _-]*(experience|background|history)"), _education_summary),
    Rule("education.school", (r"学校名称|毕业院校|就读院校", r"school|university|college"), _first_education("school")),
    Rule("education.degree", (r"学位|学历", r"degree"), _first_education("degree")),
    Rule("education.major", (r"专业(?:名称)?", r"major", r"field[ _-]*of[ _-]*study"), _first_education("major"), (r"专业资格",)),
    Rule("languages.names", (r"外语语种", r"languages?(?![ _-]*(?:level|proficiency))"), _language_names),
    Rule("languages.levels", (r"外语程度", r"语言水平", r"language[ _-]*(level|proficiency)"), _language_levels),
    Rule("internships.company", (r"企业名称", r"公司名称", r"employer", r"company"), _first_experience("company")),
    Rule("internships.department", (r"所在部门", r"部门名称", r"department"), _first_experience("department")),
    Rule("internships.title", (r"职位名称", r"岗位名称", r"job[ _-]*title", r"position[ _-]*title"), _first_experience("title")),
    Rule("internships.description", (r"岗位职责", r"主要业绩", r"工作内容", r"responsibilit"), _first_experience_description),
    Rule("internships.summary", (r"实习经历", r"工作经历", r"实践经历", r"work[ _-]*(experience|history)", r"internship[ _-]*(experience|history)"), _experience_summary),
    Rule("self_evaluation", (r"评价内容", r"自我评价", r"个人评价", r"self[ _-]*(evaluation|assessment)"), lambda p: p.get("self_evaluation")),

    Rule("links.portfolio", (r"作品集", r"portfolio", r"personal[ _-]*website"), lambda p: p.get("links", {}).get("portfolio")),
    Rule("links.github", (r"github",), lambda p: p.get("links", {}).get("github")),
)


SOURCE_WEIGHTS = {
    "label": 0.97,
    "aria_label": 0.95,
    "placeholder": 0.91,
    "name": 0.88,
    "element_id": 0.84,
    "nearby_text": 0.68,
}


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def map_field(field: FieldInfo, profile: dict[str, Any], threshold: float = 0.78) -> MatchResult:
    sources = {
        "label": _clean(field.label),
        "aria_label": _clean(field.aria_label),
        "placeholder": _clean(field.placeholder),
        "name": _clean(field.name),
        "element_id": _clean(field.element_id),
        "nearby_text": _clean(field.nearby_text),
    }
    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")
    direct = " ".join(text for k, text in sources.items() if k != "nearby_text")
    if re.search(r"紧急|联系人|推荐人|家属|监护人|父母|emergency|referr|guardian|contact person|supervisor", direct):
        return MatchResult(None, None, 0, "third_party", True)

    # Keep the best signal for each key, but do not silently resolve disagreement.
    found: dict[str, tuple[float, Rule, str]] = {}
    for rule in RULES:
        if any(re.search(p, direct, re.I) for p in rule.negative_patterns):
            continue
        for source, text in sources.items():
            if not text or (source == "nearby_text" and rule.key.startswith("personal.")):
                continue
            matches = [m for pattern in rule.patterns if (m := re.search(pattern, text, re.I))]
            if not matches:
                continue
            exact = any(m.group(0) == text for m in matches)
            score = min(0.99, SOURCE_WEIGHTS[source] + (0.02 if exact else 0))
            if rule.key not in found or score > found[rule.key][0]:
                found[rule.key] = score, rule, source
    if not found:
        return MatchResult(None, None, 0, "unknown", True)
    if len(found) > 1:
        return MatchResult(None, None, 0, "conflicting_signals", True)
    score, rule, source = next(iter(found.values()))
    value = rule.getter(profile)
    if value is None or str(value).strip() == "":
        return MatchResult(rule.key, None, score, "missing_profile_value", True)
    if field.tag.lower() == "select" or field.options is not None:
        option = find_matching_option(field.options or [], value)
        if option is None:
            return MatchResult(rule.key, None, score, "no_unique_option", True)
        value = option.get("value", option.get("label"))
    return MatchResult(rule.key, value, score, source, score < threshold)


def find_matching_option(options: list[dict[str, str]], desired: Any) -> dict[str, str] | None:
    """Only one exact normalized choice is safe. 'York' must not match 'New York'."""
    target = _clean(str(desired))
    if not target:
        return None
    matches = [o for o in options if not o.get("disabled") and
               target in {_clean(o.get("label")), _clean(o.get("value"))} and
               str(o.get("value", o.get("label", ""))).strip()]
    return matches[0] if len(matches) == 1 else None
