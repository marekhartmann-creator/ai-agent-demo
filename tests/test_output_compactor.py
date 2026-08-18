from src.output_compactor import compact_output


def test_success_gets_high_confidence_empty_evidence(tmp_path, monkeypatch):
    import src.output_compactor as oc
    monkeypatch.setattr(oc, "ARTIFACT_ROOT", tmp_path)

    report = compact_output("echo hi", stdout="hi\n", stderr="", exit_code=0)
    assert report.status == "success"
    assert report.confidence == "high"
    assert report.evidence == []
    assert not report.needs_more_context


def test_pytest_failure_extracted_with_high_confidence(tmp_path, monkeypatch):
    import src.output_compactor as oc
    monkeypatch.setattr(oc, "ARTIFACT_ROOT", tmp_path)

    stdout = "FAILED tests/test_foo.py::test_bar - AssertionError: boom\n1 failed, 2 passed"
    report = compact_output("pytest", stdout=stdout, stderr="", exit_code=1)
    assert report.status == "failure"
    assert report.confidence == "high"
    assert "test_foo.py::test_bar" in report.primary_error


def test_unrecognized_failure_needs_more_context(tmp_path, monkeypatch):
    import src.output_compactor as oc
    monkeypatch.setattr(oc, "ARTIFACT_ROOT", tmp_path)

    report = compact_output("some-tool", stdout="something went wrong somehow", stderr="", exit_code=1)
    assert report.confidence == "low"
    assert report.needs_more_context


def test_raw_output_always_saved_to_disk(tmp_path, monkeypatch):
    import src.output_compactor as oc
    monkeypatch.setattr(oc, "ARTIFACT_ROOT", tmp_path)

    report = compact_output("echo hi", stdout="full raw output here", stderr="", exit_code=0)
    from pathlib import Path
    assert Path(report.raw_output_path).read_text(encoding="utf-8") == "full raw output here"
