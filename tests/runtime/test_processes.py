from pura_manager.runtime.processes import SubprocessRunner


def test_run_captures_output_and_status() -> None:
    result = SubprocessRunner().run(["sh", "-c", "printf out; printf err >&2; exit 3"])
    assert (result.returncode, result.stdout, result.stderr) == (3, b"out", b"err")
