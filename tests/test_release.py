import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="PowerShell 7 is required")
def test_packaging_clean_checkout_excludes_private_configuration(tmp_path):
    root = Path(__file__).resolve().parents[1]
    seed = tmp_path / "checkout"
    output = tmp_path / "release"

    def package(source, destination):
        subprocess.run(
            [
                shutil.which("pwsh"), "-NoLogo", "-NoProfile", "-NonInteractive",
                "-File", str(source / "scripts" / "New-SubmissionRepository.ps1"),
                "-Destination", str(destination),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    package(root, seed)
    assert not (seed / "docs").exists()
    private_files = [
        ".env", ".env.production", "private.key", ".azure/profile.json",
        ".local/auth.json", "infra/main.parameters.json", "infra/private-auth.json",
    ]
    for relative in private_files:
        path = seed / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("SYNTHETIC-PRIVATE-CONFIGURATION", encoding="utf-8")

    package(seed, output)

    assert all(not (output / relative).exists() for relative in private_files)
    assert (output / ".env.sample").read_bytes() == (seed / ".env.sample").read_bytes()
    assert (output / "infra" / "main.parameters.example.json").is_file()
    assert (output / "src" / "ci_investigator" / "main.py").is_file()
