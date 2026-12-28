"""Pure-Python deterministic static quality & security analyzer for HTML, CSS, JS, and Python metrics."""
import re
import time
from .base import AnalyzerResult, NormalizedFinding, NormalizedMetric

_JS_CHECKS = [
    ("js-no-eval", "Avoid `eval()` / dynamic code execution", "high", "security", "security_scanner",
     re.compile(r"\beval\s*\("), "Replace `eval()` with safe structured parsing or explicit logic."),
    ("js-inner-html", "Potential XSS via `innerHTML` assignment", "high", "security", "security_scanner",
     re.compile(r"\.innerHTML\s*="), "Prefer `textContent` or safe DOM creation to prevent XSS."),
    ("js-document-write", "Avoid `document.write()`", "medium", "security", "security_scanner",
     re.compile(r"\bdocument\.write\s*\("), "Use standard DOM APIs instead of `document.write()`."),
    ("js-console-log", "Debug `console.log()` left in source", "low", "style", "static_analyzer",
     re.compile(r"\bconsole\.log\s*\("), "Remove debug logging or replace with a controlled logger."),
    ("js-var-usage", "Legacy `var` declaration used", "low", "style", "static_analyzer",
     re.compile(r"\bvar\s+[A-Za-z_$]"), "Prefer block-scoped `const` or `let`."),
    ("js-http-url", "Insecure `http://` external URL", "medium", "security", "security_scanner",
     re.compile(r"""['"]http://(?!localhost|127\.0\.0\.1)"""), "Use `https://` for external resources."),
]

_HTML_CHECKS = [
    ("html-inline-script", "Inline event handler attribute in HTML", "medium", "security", "security_scanner",
     re.compile(r"\bon(?:click|load|error|mouseover|submit)\s*=", re.IGNORECASE),
     "Attach event listeners via `addEventListener` in JavaScript instead of inline attributes."),
    ("html-http-link", "Insecure `http://` resource URL in HTML", "medium", "security", "security_scanner",
     re.compile(r"""(?:src|href)\s*=\s*['"]http://(?!localhost|127\.0\.0\.1)""", re.IGNORECASE),
     "Switch external links and assets to `https://`."),
    ("html-target-blank", "External `target=\"_blank\"` link missing `rel=\"noopener\"`", "low", "security", "security_scanner",
     re.compile(r"""<a\b[^>]*target\s*=\s*['"]_blank['"](?![^>]*noopener)[^>]*>""", re.IGNORECASE),
     'Add `rel="noopener noreferrer"` to links with `target="_blank"`.'),
]

_IMG_NO_ALT_RE = re.compile(r"<img\b(?![^>]*\balt\s*=)[^>]*>", re.IGNORECASE)
_IMPORTANT_RE = re.compile(r"!\s*important\b", re.IGNORECASE)


def run_web_static_analysis(file_map: dict[str, str]) -> AnalyzerResult:
    """
    Compute real LOC/comment metrics across source files and run deterministic HTML/CSS/JS checks.
    Zero external CLI dependencies; never executes repository code.
    """
    start = time.monotonic()
    findings: list[NormalizedFinding] = []
    metrics: list[NormalizedMetric] = []
    total_loc = 0
    total_comments = 0
    analyzed_count = 0

    for path, content in file_map.items():
        if not content:
            continue
        lower = path.lower()
        is_py = lower.endswith((".py", ".pyi"))
        is_js = lower.endswith((".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"))
        is_html = lower.endswith((".html", ".htm"))
        is_css = lower.endswith((".css", ".scss"))
        if not (is_py or is_js or is_html or is_css):
            continue

        analyzed_count += 1
        lines = content.splitlines()
        code_lines = 0
        comment_lines = 0
        css_important_count = 0

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            if is_py and stripped.startswith("#"):
                comment_lines += 1
            elif (is_js or is_css) and stripped.startswith(("//", "/*", "*", "*/")):
                comment_lines += 1
            elif is_html and stripped.startswith(("<!--", "-->")):
                comment_lines += 1
            else:
                code_lines += 1

            if is_js:
                for rule_id, title, sev, cat, src_type, pattern, fix in _JS_CHECKS:
                    if pattern.search(line):
                        findings.append(
                            NormalizedFinding(
                                title=title,
                                description=f"Detected `{rule_id}` pattern in `{path}` at line {idx}.",
                                severity=sev,
                                category=cat,
                                source_type=src_type,
                                source_tool="web_static",
                                rule_id=rule_id,
                                file_path=path,
                                line_number=idx,
                                end_line=idx,
                                evidence=stripped[:200],
                                recommended_fix=fix,
                                scope_key=f"{rule_id}:{stripped[:60]}",
                            )
                        )

            if is_html:
                for rule_id, title, sev, cat, src_type, pattern, fix in _HTML_CHECKS:
                    if pattern.search(line):
                        findings.append(
                            NormalizedFinding(
                                title=title,
                                description=f"Detected `{rule_id}` issue in `{path}` at line {idx}.",
                                severity=sev,
                                category=cat,
                                source_type=src_type,
                                source_tool="web_static",
                                rule_id=rule_id,
                                file_path=path,
                                line_number=idx,
                                end_line=idx,
                                evidence=stripped[:200],
                                recommended_fix=fix,
                                scope_key=f"{rule_id}:{stripped[:60]}",
                            )
                        )
                if _IMG_NO_ALT_RE.search(line):
                    findings.append(
                        NormalizedFinding(
                            title="Image tag missing `alt` attribute",
                            description="Images without `alt` attributes hurt accessibility and SEO.",
                            severity="low",
                            category="maintainability",
                            source_type="static_analyzer",
                            source_tool="web_static",
                            rule_id="html-img-alt",
                            file_path=path,
                            line_number=idx,
                            end_line=idx,
                            evidence=stripped[:200],
                            recommended_fix='Add a descriptive `alt="..."` attribute (or `alt=""` for decorative images).',
                            scope_key=f"html-img-alt:{stripped[:60]}",
                        )
                    )

            if is_css and _IMPORTANT_RE.search(line):
                css_important_count += 1

        if is_css and css_important_count >= 5:
            findings.append(
                NormalizedFinding(
                    title=f"Excessive `!important` usage ({css_important_count} occurrences)",
                    description="Heavy use of `!important` increases CSS specificity debt and complicates maintenance.",
                    severity="low",
                    category="maintainability",
                    source_type="static_analyzer",
                    source_tool="web_static",
                    rule_id="css-important-overuse",
                    file_path=path,
                    line_number=None,
                    evidence=f"{css_important_count} `!important` declarations detected",
                    recommended_fix="Refactor selector specificity or cascade order to avoid `!important`.",
                    scope_key="css-important-overuse",
                    location_verified=False,
                )
            )

        if is_html:
            if "<title" not in content.lower():
                findings.append(
                    NormalizedFinding(
                        title="HTML document missing `<title>` element",
                        description="Every HTML document should define a `<title>` for accessibility and search visibility.",
                        severity="low",
                        category="maintainability",
                        source_type="static_analyzer",
                        source_tool="web_static",
                        rule_id="html-missing-title",
                        file_path=path,
                        line_number=1,
                        end_line=1,
                        recommended_fix="Add a descriptive `<title>` inside `<head>`.",
                        scope_key="html-missing-title",
                    )
                )
            if "name=\"viewport\"" not in content.lower() and "name='viewport'" not in content.lower():
                findings.append(
                    NormalizedFinding(
                        title="HTML document missing responsive viewport meta tag",
                        description="Missing `<meta name=\"viewport\">` degrades rendering on mobile screens.",
                        severity="low",
                        category="maintainability",
                        source_type="static_analyzer",
                        source_tool="web_static",
                        rule_id="html-missing-viewport",
                        file_path=path,
                        line_number=1,
                        end_line=1,
                        recommended_fix='Add `<meta name="viewport" content="width=device-width, initial-scale=1.0">`.',
                        scope_key="html-missing-viewport",
                    )
                )

        total_loc += code_lines
        total_comments += comment_lines
        metrics.append(
            NormalizedMetric(
                metric_type="lines_of_code",
                value=float(code_lines),
                source_tool="web_static",
                file_path=path,
                unit="lines",
                details={"comment_lines": comment_lines, "total_lines": len(lines)},
            )
        )
        if comment_lines > 0:
            metrics.append(
                NormalizedMetric(
                    metric_type="comment_lines",
                    value=float(comment_lines),
                    source_tool="web_static",
                    file_path=path,
                    unit="lines",
                )
            )

    if analyzed_count == 0:
        return AnalyzerResult(tool_name="web_static", status="skipped", error_detail="No source files in scope.")

    return AnalyzerResult(
        tool_name="web_static",
        status="succeeded",
        tool_version="1.0",
        duration_ms=int((time.monotonic() - start) * 1000),
        findings=findings,
        metrics=metrics,
    )
