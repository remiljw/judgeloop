from judgeloop.verdict import Finding, Quorum, Severity, Verdict, approved_by, parse_verdict


def test_parses_the_last_json_verdict_in_the_text():
    text = (
        'Example shape: {"approved": true}\n'
        "I checked the diff.\n"
        '{"approved": false, "summary": "one bug", "findings": '
        '[{"severity": "major", "file": "a.py", "issue": "off by one", "fix": "use <="}]}'
    )
    verdict = parse_verdict("grok", text)
    assert verdict == Verdict(
        judge="grok",
        approved=False,
        summary="one bug",
        findings=(Finding(Severity.MAJOR, "off by one", "a.py", "use <="),),
    )


def test_parses_a_verdict_inside_a_code_fence():
    text = 'Done.\n```json\n{"approved": true, "summary": "fine", "findings": []}\n```'
    assert parse_verdict("agy", text) == Verdict("agy", True, "fine", ())


def test_no_verdict_returns_none():
    assert parse_verdict("agy", "I could not finish the review.") is None
    assert parse_verdict("agy", '{"summary": "no approved key"}') is None


def test_approved_must_be_a_real_boolean():
    assert parse_verdict("agy", '{"approved": "yes", "findings": []}') is None


def test_unknown_severity_counts_as_major():
    verdict = parse_verdict("agy", '{"approved": false, "findings": [{"severity": "weird", "issue": "x"}]}')
    assert verdict.findings[0].severity is Severity.MAJOR


def test_a_finding_without_an_issue_is_dropped():
    verdict = parse_verdict("agy", '{"approved": true, "findings": [{"severity": "minor"}]}')
    assert verdict.findings == ()


def _verdict(approved, *severities):
    return Verdict("j", approved, "", tuple(Finding(s, "issue") for s in severities))


def test_judge_approval_needs_no_finding_at_or_above_the_threshold():
    assert _verdict(True, Severity.MINOR).passes(Severity.MAJOR)
    assert not _verdict(True, Severity.MAJOR).passes(Severity.MAJOR)
    assert not _verdict(False).passes(Severity.MAJOR)
    assert _verdict(True).passes(Severity.MINOR)
    assert not _verdict(True, Severity.MINOR).passes(Severity.MINOR)


def test_quorum_rules():
    yes, no = _verdict(True), _verdict(False)
    assert approved_by(Quorum.ALL, [yes, yes], Severity.MAJOR)
    assert not approved_by(Quorum.ALL, [yes, no], Severity.MAJOR)
    assert approved_by(Quorum.ANY, [no, yes], Severity.MAJOR)
    assert not approved_by(Quorum.ANY, [no, no], Severity.MAJOR)
    assert approved_by(Quorum.MAJORITY, [yes, yes, no], Severity.MAJOR)
    assert not approved_by(Quorum.MAJORITY, [yes, no], Severity.MAJOR)
