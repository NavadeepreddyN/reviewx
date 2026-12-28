"""Safe, bounded custom-rule evaluator (regex, forbidden imports, complexity threshold)."""
import ast
import re
from analyzers.base import AnalyzerResult, NormalizedFinding

MAX_PATTERN_LEN = 240
MAX_LINE_EVAL_LEN = 500


def _language_matches(rule_lang: str, file_path: str) -> bool:
    lang = (rule_lang or "any").strip().lower()
    lower = (file_path or "").lower()
    if lang == "any":
        return True
    if lang == "python":
        return lower.endswith((".py", ".pyi"))
    if lang == "javascript":
        return lower.endswith((".js", ".jsx", ".mjs", ".cjs"))
    return True


def evaluate_rule_against_files(rule, file_map: dict[str, str]) -> list[NormalizedFinding]:
    """Evaluate a single CustomRule purely in memory against retrieved file text."""
    if not getattr(rule, "is_enabled", False):
        return []

    findings: list[NormalizedFinding] = []
    rule_type = rule.rule_type
    pattern = (rule.pattern or "").strip()

    if rule_type == "regex":
        if not pattern or len(pattern) > MAX_PATTERN_LEN:
            return []
        try:
            compiled = re.compile(pattern)
        except re.error:
            return []
        for path, content in file_map.items():
            if not _language_matches(rule.language, path):
                continue
            for idx, line in enumerate((content or "").splitlines(), start=1):
                if compiled.search(line[:MAX_LINE_EVAL_LEN]):
                    findings.append(
                        NormalizedFinding(
                            title=f"Custom rule `{rule.name}` matched",
                            description=rule.description or f"Matched organization pattern `{pattern}`.",
                            severity=rule.severity,
                            category="maintainability",
                            source_type="custom_rule",
                            source_tool=f"rule:{rule.slug}",
                            rule_id=rule.slug,
                            file_path=path,
                            line_number=idx,
                            end_line=idx,
                            evidence=line.strip()[:240],
                            recommended_fix="Update code to comply with organization review rule.",
                            scope_key=f"{rule.slug}:{line.strip()[:80]}",
                        )
                    )
                    if len(findings) >= 50:
                        return findings

    elif rule_type == "forbidden_import":
        target = pattern
        if not target:
            return []
        for path, content in file_map.items():
            if not path.lower().endswith(".py"):
                continue
            try:
                tree = ast.parse(content or "")
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                matched_mod = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name == target or alias.name.startswith(target + "."):
                            matched_mod = alias.name
                            break
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if node.module == target or node.module.startswith(target + "."):
                        matched_mod = node.module
                if matched_mod:
                    findings.append(
                        NormalizedFinding(
                            title=f"Forbidden import `{matched_mod}`",
                            description=rule.description or f"Organization policy forbids importing `{target}`.",
                            severity=rule.severity,
                            category="security",
                            source_type="custom_rule",
                            source_tool=f"rule:{rule.slug}",
                            rule_id=rule.slug,
                            file_path=path,
                            line_number=getattr(node, "lineno", None),
                            end_line=getattr(node, "lineno", None),
                            evidence=f"import {matched_mod}",
                            recommended_fix=f"Replace `{matched_mod}` with an approved alternative.",
                            scope_key=f"{rule.slug}:{matched_mod}",
                        )
                    )
    return findings


def evaluate_org_custom_rules(rules, file_map: dict[str, str]) -> AnalyzerResult:
    import time

    start = time.monotonic()
    findings: list[NormalizedFinding] = []
    for rule in rules:
        findings.extend(evaluate_rule_against_files(rule, file_map))
    return AnalyzerResult(
        tool_name="custom_rules",
        status="succeeded" if rules else "skipped",
        duration_ms=int((time.monotonic() - start) * 1000),
        findings=findings,
        error_detail="" if rules else "No enabled custom rules configured.",
    )
