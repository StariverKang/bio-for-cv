#!/usr/bin/env python3
"""Validate the strict four-line output contract for this skill."""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path


MAX_VISIBLE_CHARACTERS = 120
MIN_VISIBLE_CHARACTERS = 70
PREFERRED_MIN_VISIBLE_CHARACTERS = 80
MIN_TOTAL_VISIBLE_CHARACTERS = 280
NUMBERED_LINE = re.compile(
    r"^\s*(?:(?P<plain>[1-4])[.、．)]|[（(](?P<wrapped>[1-4])[）)])\s*(?P<body>.*?)\s*$"
)
FORBIDDEN_PUNCTUATION = {
    ":": "ASCII colon",
    "：": "Chinese colon",
    "—": "em dash",
    "–": "en dash",
}
TRUNCATED_COPYWRITING = re.compile(r"(?i)(?<![A-Za-z])copy(?![A-Za-z])")
REDUNDANT_EDUCATION_INSTITUTION = re.compile(
    r"[\u4e00-\u9fff]{2,24}(?:\u5927\u5b66|\u5b66\u9662)"
    r"(?=[\u4e00-\u9fffA-Za-z0-9]{0,12}(?:\u4e13\u4e1a|\u80cc\u666f|\u672c\u79d1|\u7855\u58eb|\u535a\u58eb))"
)
EXPERIENCE_NARRATION = (
    (re.compile(r"曾(?:在|于|获|任|负责|参与|完成)"), "experience narration"),
    (re.compile(r"(?:荣获|斩获|获得).{0,24}(?:奖|第?[一二三四五六七八九十百\d]+名|Top\s*\d)"), "award narration"),
    (re.compile(r"第[一二三四五六七八九十百\d]+名"), "specific ranking"),
    (re.compile(r"(?i)Top\s*\d+(?:\.\d+)?\s*%"), "specific percentile ranking"),
)
TARGET_LEAKAGE = (
    (re.compile(r"(?:职业)?定位.{0,24}(?:实习|岗位|职位)"), "job-target positioning"),
    (re.compile(r"面向.{0,36}(?:券商|公司|团队|岗位|职位|研究组|业务组|实习)"), "employer or JD framing"),
    (re.compile(r"(?:适配|匹配|契合).{0,20}(?:公司|团队|岗位|职位|JD|需求)"), "explicit fit explanation"),
    (re.compile(r"(?:目标|该)(?:公司|团队|岗位|职位|JD)"), "target-employer reference"),
    (re.compile(r"可将.{0,48}(?:用于|迁移至)"), "future transfer statement"),
    (re.compile(r"(?:快速|尽快)进入.{0,24}(?:场景|岗位|团队|工作)"), "expected-role statement"),
)

# Longest and more specific terms must appear first so that, for example,
# ``Prompt`` is not extracted from ``Prompt Engineering``.
SEMANTIC_TERMS = (
    ("Chain-of-Thought Prompting", "method"),
    ("Top-down/Bottom-up", "method"),
    ("Human-in-the-loop", "quality_mechanism"),
    ("Prompt Engineering", "method"),
    ("Agentic Workflow", "ai_system_pattern"),
    ("Sales Qualified Lead", "business_stage"),
    ("PostgreSQL", "database"),
    ("JavaScript", "programming_language"),
    ("TypeScript", "programming_language"),
    ("A/B Testing", "method"),
    ("检索增强生成", "ai_technology"),
    ("提示词工程", "method"),
    ("Power BI", "software_tool"),
    ("Benchmark", "method"),
    ("FastAPI", "framework"),
    ("Tableau", "software_tool"),
    ("Instagram", "platform"),
    ("Google Ads", "platform"),
    ("Meta Ads", "platform"),
    ("MySQL", "database"),
    ("Python", "programming_language"),
    ("React", "library"),
    ("Prompt", "prompt_artifact"),
    ("提示词", "prompt_artifact"),
    ("Funnel", "method"),
    ("RAG", "ai_technology"),
    ("LLM", "ai_technology"),
    ("NLP", "ai_technology"),
    ("Embedding", "ai_technology"),
    ("Workflow", "ai_system_pattern"),
    ("Agent", "ai_system_pattern"),
    ("CoT", "method"),
    ("AI Skill", "capability_package"),
    ("SQL", "query_language"),
    ("Excel", "software_tool"),
    ("SPSS", "software_tool"),
    ("HITL", "quality_mechanism"),
    ("Evals", "evaluation_method"),
    ("API", "interface"),
    ("TikTok", "platform"),
    ("CTR", "metric"),
    ("CVR", "metric"),
    ("ROAS", "metric"),
    ("ROI", "metric"),
    ("CAC", "metric"),
    ("LTV", "metric"),
)
SEMANTIC_TERM_PATTERN = re.compile(
    "|".join(
        f"(?P<t{index}>{re.escape(term)})"
        for index, (term, _) in enumerate(SEMANTIC_TERMS)
    ),
    re.IGNORECASE,
)
SEMANTIC_CATEGORY_LABELS = {
    "method": "方法",
    "prompt_artifact": "提示词文本",
    "ai_technology": "AI技术",
    "programming_language": "编程语言",
    "query_language": "查询语言",
    "software_tool": "软件工具",
    "framework": "框架",
    "library": "开发库",
    "database": "数据库",
    "quality_mechanism": "质量机制",
    "evaluation_method": "评估方法",
    "interface": "接口",
    "platform": "平台",
    "metric": "指标",
    "business_stage": "业务阶段",
    "ai_system_pattern": "AI系统形态",
    "capability_package": "能力封装",
}
ENUMERATION_CONNECTOR = re.compile(r"\s*(?:、|,|，|/|及|与|和)\s*")
CATCH_ALL_PATTERN = re.compile(
    r"(?P<items>[^。；;，,]{1,120}?)等(?P<label>工具|技术|方法|语言|指标|框架|库|平台|机制|接口|数据库)"
)
CATCH_ALL_CATEGORIES = {
    "工具": {"software_tool"},
    "技术": {"ai_technology"},
    "方法": {"method", "evaluation_method"},
    "语言": {"programming_language", "query_language"},
    "指标": {"metric"},
    "框架": {"framework"},
    "库": {"library"},
    "平台": {"platform"},
    "机制": {"quality_mechanism"},
    "接口": {"interface"},
    "数据库": {"database"},
}


HOLLOW_CONVERSION_PHRASES = (
    "把问题转化为",
    "将问题转化为",
    "转化为需求、方案和优先级",
    "转化为需求，方案和优先级",
    "需求清单、体验优化建议",
    "体验优化建议和可执行运营动作",
    "可执行运营动作",
    "转化为产品或运营动作",
    "转化为产品和运营策略",
    "转化为可落地的产品与运营动作",
    "转化为可分析框架",
    "形成可执行判断",
    "转化为运营策略与验证路径",
    "转化为清晰需求与验证路径",
    "将洞察转化为产品或运营动作",
)
HOLLOW_OBJECT_STEMS = {
    "问题",
    "需求",
    "方案",
    "优先级",
    "洞察",
    "反馈",
    "策略",
    "动作",
    "建议",
    "框架",
    "判断",
    "路径",
    "优化建议",
    "需求清单",
    "运营动作",
    "运营策略",
    "验证路径",
    "可执行判断",
    "可分析框架",
    "可执行运营动作",
    "体验优化建议",
    "产品动作",
    "清晰需求",
}
OBJECT_SPLITTER = re.compile(r"[、，,/]|以及|及|与|和")
CONVERSION_TAIL = re.compile(r"(?:转化为|转化成|形成|输出)(?P<objects>[^。；;]+)")
HOLLOW_OBJECT_PREFIX = re.compile(
    r"^(?:可执行的|可落地的|可分析的|可追踪的|可验证的|可验收的|可讨论的|可复用的|"
    r"清晰的|明确的|可执行|可落地|可分析|可追踪|可验证|可验收|可讨论|可复用|清晰|明确)"
)
SLIPPAGE_TERM = re.compile(r"滑点|slippage", re.IGNORECASE)
SLIPPAGE_MECHANISM = re.compile(
    r"盘口|扰动价格|价格扰动|成交价|价格冲击|price\s*impact|即滑点|也就是滑点",
    re.IGNORECASE,
)
LOW_ALTITUDE_PATTERNS = (
    (re.compile(r"而不是|否则|避免"), "negative coda"),
    (
        re.compile(
            r"各说各话|互相打架|反复追问|口头复述|口头对齐|自动执行按钮|"
            r"还能不能|是不是|有没有|会不会|能不能|要不要|该不该|行不行|好不好|"
            r"只追一个|当下热词|先被看见|各说一个|搞定|弄清|搞清|给到|看清|看懂|说白了"
        ),
        "colloquial wording",
    ),
    (
        re.compile(
            r"哪些|哪个|哪种|哪类|哪一类|哪里|是否|会否|与否|能否|还是|"
            r"必须|应该|不该|应当|务必|"
            r"落到|落在|拆成|拆开|守住|稳住|盯住|咬住"
        ),
        "spoken interrogative or obligation",
    ),
    (
        re.compile(
            r"标成待办|写进每日|每日问题|优先跟进谁|卡在哪|哪句|哪一步|哪一环|哪一条|"
            r"先改哪里|先改演示|停住后|难以及时收回|混进互不相关|未关闭|认领|"
            r"责任人缺失|更新中断|信息遗漏"
        ),
        "execution detail",
    ),
    (
        re.compile(
            r"问题陈述|现有路径|期望状态|前后对比|指令演示|场景化使用|权限继承|"
            r"不一次性替换|审计日志|审计记录|曝光只说明"
        ),
        "experience-detail rewrite",
    ),
)
TICKET_HABIT = re.compile(r"待办|认领|遗漏|提醒|复查|负责人")
BUSINESS_NONSENSE = (
    (
        re.compile(r"版式节奏|更新节奏|协作节奏|沟通节奏|同步节奏|交付节奏"),
        "decorative cadence",
    ),
    (
        re.compile(r"AI编程工具|可运行原型|可交互原型|原型验证|熟悉产品定义"),
        "generic product or prototype claim",
    ),
    (
        re.compile(r"可回看|确认留痕|留痕"),
        "compressed pseudo-procedure",
    ),
    (
        re.compile(r"参与门槛和入口设计|钩子、信息层级|信息层级和渠道"),
        "unrelated triad",
    ),
)
STOCK_LIMITS = (
    ("Benchmark", 1),
    ("口径", 1),
    ("节奏", 1),
    ("原型", 1),
    ("人工确认", 1),
    ("卖点表达", 1),
)
ENUMERATION = re.compile(
    r"(?:[^，。；;\s]{1,16}、){1,6}[^，。；;]{1,24}"
)
WORK_LAYERS = (
    ("content_craft", ("内容钩子", "文案钩子", "行动号召", "钩子")),
    ("layout", ("信息层级", "画面重点", "主视觉", "版式")),
    ("channel", ("渠道组合", "渠道打法")),
    ("offer", ("卖点表达",)),
    ("friction", ("参与门槛",)),
    ("entry", ("入口设计",)),
)


class ValidationError(ValueError):
    """Raised when output violates the skill contract."""


def normalize_deliverable_object(text: str) -> str:
    """Strip empty modifiers so category nouns can be compared exactly."""
    cleaned = text.strip().strip("的")
    cleaned = HOLLOW_OBJECT_PREFIX.sub("", cleaned).strip().strip("的")
    return cleaned


def validate_hollow_conversion(body: str, line_number: int) -> None:
    """Reject conversion clauses that only contain generic deliverable labels."""
    for phrase in HOLLOW_CONVERSION_PHRASES:
        if phrase in body:
            raise ValidationError(
                f"line {line_number} uses hollow conversion phrasing ({phrase}); "
                "keep observable problem types and a verifiable deliverable"
            )

    for match in CONVERSION_TAIL.finditer(body):
        parts = [
            normalize_deliverable_object(part)
            for part in OBJECT_SPLITTER.split(match.group("objects"))
            if part.strip()
        ]
        if len(parts) >= 2 and all(part in HOLLOW_OBJECT_STEMS for part in parts):
            raise ValidationError(
                f"line {line_number} converts only generic category nouns "
                f"({', '.join(parts)}); name the concrete object from the evidence matrix"
            )


def layers_in(text: str) -> set[str]:
    """Map concrete work words to layers, preferring the longest term."""
    found: set[str] = set()
    occupied = [False] * len(text)
    terms = [
        (len(word), word, layer)
        for layer, words in WORK_LAYERS
        for word in words
    ]
    for _, word, layer in sorted(terms, reverse=True):
        start = 0
        while True:
            index = text.find(word, start)
            if index < 0:
                break
            span = range(index, index + len(word))
            if not any(occupied[position] for position in span):
                for position in span:
                    occupied[position] = True
                found.add(layer)
            start = index + len(word)
    return found


def validate_business_line(body: str, line_number: int) -> None:
    """Reject stock phrases and enumerations that mix unrelated work layers."""
    for pattern, label in BUSINESS_NONSENSE:
        match = pattern.search(body)
        if match:
            raise ValidationError(
                f"line {line_number} breaks business coherence ({label}: {match.group(0)}); "
                "name this role's actual task sequence and artifact, not a reusable formula"
            )

    for enumeration in ENUMERATION.finditer(body):
        if len(layers_in(enumeration.group(0))) >= 2:
            raise ValidationError(
                f"line {line_number} breaks business coherence (mixed-layer enumeration); "
                "items joined in one list must be the same kind of object or consecutive "
                "steps in this role's work"
            )


def validate_stock_repetition(bodies: list[str]) -> None:
    """Stop one filler from becoming the default sentence for every role."""
    joined = "\n".join(bodies)
    for word, limit in STOCK_LIMITS:
        count = joined.count(word)
        if count > limit:
            raise ValidationError(
                f"stock wording {word} appears {count} times across the four lines; "
                f"use it in at most {limit} line, and only when this role's work turns on it"
            )


def validate_low_altitude(body: str, line_number: int) -> None:
    """Reject spoken asides, daily tickets, and experience-section procedures."""
    for pattern, label in LOW_ALTITUDE_PATTERNS:
        match = pattern.search(body)
        if match:
            raise ValidationError(
                f"line {line_number} uses low-altitude wording ({label}: {match.group(0)}); "
                "keep capability domains and judgment dimensions, and leave spoken checks, "
                "daily tickets, and experience procedures out of the summary"
            )


def validate_orphan_mechanism_terms(body: str, line_number: int) -> None:
    """Reject mechanism jargon that is not attached to a stated mechanism."""
    if SLIPPAGE_TERM.search(body) and not SLIPPAGE_MECHANISM.search(body):
        raise ValidationError(
            f"line {line_number} uses 滑点/Slippage without a mechanism such as "
            "盘口 thickness or price impact; write the mechanism in plain language first"
        )


def visible_length(text: str) -> int:
    """Count non-whitespace Unicode code points after NFC normalization."""
    normalized = unicodedata.normalize("NFC", text)
    return sum(not character.isspace() for character in normalized)


def semantic_terms(text: str) -> list[tuple[str, str, int, int]]:
    """Return recognized terms with semantic categories and spans."""
    matches: list[tuple[str, str, int, int]] = []
    for match in SEMANTIC_TERM_PATTERN.finditer(text):
        term_index = int(match.lastgroup[1:])
        _, category = SEMANTIC_TERMS[term_index]
        matches.append((match.group(), category, match.start(), match.end()))
    return matches


def validate_semantic_enumerations(body: str, line_number: int) -> None:
    """Reject lists that flatten methods, technologies, languages, and tools."""
    terms = semantic_terms(body)
    for left, right in zip(terms, terms[1:]):
        connector = body[left[3] : right[2]]
        if ENUMERATION_CONNECTOR.fullmatch(connector) and left[1] != right[1]:
            left_label = SEMANTIC_CATEGORY_LABELS[left[1]]
            right_label = SEMANTIC_CATEGORY_LABELS[right[1]]
            raise ValidationError(
                f"line {line_number} bare-enumerates {left[0]} ({left_label}) and "
                f"{right[0]} ({right_label}); split the categories and give each "
                "an accurate predicate"
            )

    for catch_all in CATCH_ALL_PATTERN.finditer(body):
        label = catch_all.group("label")
        allowed_categories = CATCH_ALL_CATEGORIES[label]
        listed_terms = semantic_terms(catch_all.group("items"))
        for term, category, _, _ in listed_terms:
            if category not in allowed_categories:
                category_label = SEMANTIC_CATEGORY_LABELS[category]
                raise ValidationError(
                    f"line {line_number} classifies {term} ({category_label}) as "
                    f"{label}; use its real semantic category and an accurate action"
                )


def validate(text: str, *, allow_school: bool = False) -> list[tuple[str, int]]:
    """Return normalized bodies and counts, or raise ValidationError."""
    normalized = unicodedata.normalize("NFC", text)
    lines = [line for line in normalized.splitlines() if line.strip()]

    if len(lines) != 4:
        raise ValidationError(f"expected exactly 4 non-empty lines, found {len(lines)}")

    validated: list[tuple[str, int]] = []
    for expected_number, line in enumerate(lines, start=1):
        match = NUMBERED_LINE.fullmatch(line)
        if not match:
            raise ValidationError(
                f"line {expected_number} must start with a supported number marker"
            )

        actual_number = int(match.group("plain") or match.group("wrapped"))
        if actual_number != expected_number:
            raise ValidationError(
                f"line {expected_number} uses number {actual_number}; expected {expected_number}"
            )

        body = match.group("body").strip()
        if not body:
            raise ValidationError(f"line {expected_number} has an empty body")

        for punctuation, label in FORBIDDEN_PUNCTUATION.items():
            if punctuation in body:
                raise ValidationError(
                    f"line {expected_number} contains {label}; "
                    "write the hierarchy as a natural sentence"
                )

        if TRUNCATED_COPYWRITING.search(body):
            raise ValidationError(
                f"line {expected_number} uses truncated 'Copy'; "
                "write '英文文案撰写' or the complete term 'Copywriting'"
            )

        if not allow_school and REDUNDANT_EDUCATION_INSTITUTION.search(body):
            raise ValidationError(
                f"line {expected_number} repeats an education institution; "
                "resume-top summaries should keep only the relevant major or "
                "discipline background"
            )

        for pattern, label in EXPERIENCE_NARRATION:
            if pattern.search(body):
                raise ValidationError(
                    f"line {expected_number} contains {label}; "
                    "summarize the supported ability instead of the specific experience"
                )

        for pattern, label in TARGET_LEAKAGE:
            if pattern.search(body):
                raise ValidationError(
                    f"line {expected_number} contains {label}; "
                    "write the candidate's existing ability and value instead"
                )

        validate_semantic_enumerations(body, expected_number)
        validate_hollow_conversion(body, expected_number)
        validate_orphan_mechanism_terms(body, expected_number)
        validate_low_altitude(body, expected_number)
        validate_business_line(body, expected_number)

        count = visible_length(body)
        if count < MIN_VISIBLE_CHARACTERS:
            raise ValidationError(
                f"line {expected_number} has {count} visible characters; "
                f"minimum is {MIN_VISIBLE_CHARACTERS}"
            )
        if count > MAX_VISIBLE_CHARACTERS:
            raise ValidationError(
                f"line {expected_number} has {count} visible characters; "
                f"maximum is {MAX_VISIBLE_CHARACTERS}"
            )
        validated.append((body, count))

    validate_stock_repetition([body for body, _ in validated])

    ticket_hits = [
        index
        for index, (body, _) in enumerate(validated, start=1)
        if TICKET_HABIT.search(body)
    ]
    if len(ticket_hits) >= 2:
        joined = ", ".join(str(index) for index in ticket_hits)
        raise ValidationError(
            "low-altitude wording (repeated ticket chasing on lines "
            f"{joined}); rewrite the summary around capability domains "
            "and judgment dimensions"
        )

    total_count = sum(count for _, count in validated)
    if total_count < MIN_TOTAL_VISIBLE_CHARACTERS:
        raise ValidationError(
            f"four lines have {total_count} visible characters in total; "
            f"minimum is {MIN_TOTAL_VISIBLE_CHARACTERS}"
        )

    return validated


def read_text(input_path: str | None) -> str:
    if input_path in (None, "-"):
        return sys.stdin.read()
    return Path(input_path).read_text(encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Validate four rich, candidate-centered self-summary lines of 70-120 "
            "characters each, preferably 80 or more, and at least 280 characters "
            "in total, without colons, dash-based fragments, truncated Copywriting, "
            "specific experience narration, employer/JD framing, mixed-category "
            "keyword enumeration, colloquial wording, or execution-detail leakage; "
            "education institutions are omitted by default."
        )
    )
    parser.add_argument(
        "input",
        nargs="?",
        help="UTF-8 text file to validate; omit or use '-' to read stdin.",
    )
    parser.add_argument(
        "--allow-school",
        action="store_true",
        help=(
            "Allow an education institution for a standalone bio; resume-top "
            "summaries should use the default and omit it."
        ),
    )
    args = parser.parse_args()

    try:
        validated = validate(read_text(args.input), allow_school=args.allow_school)
    except (OSError, UnicodeError, ValidationError) as error:
        print(f"INVALID: {error}", file=sys.stderr)
        return 1

    print("VALID")
    for index, (_, count) in enumerate(validated, start=1):
        preferred_note = (
            f"  preferred {PREFERRED_MIN_VISIBLE_CHARACTERS}+"
            if count < PREFERRED_MIN_VISIBLE_CHARACTERS
            else ""
        )
        print(f"{index}: {count}/{MAX_VISIBLE_CHARACTERS}{preferred_note}")
    print(f"total: {sum(count for _, count in validated)}/{MIN_TOTAL_VISIBLE_CHARACTERS} minimum")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
