import pytest

from ci_investigator.knowledge import detect_ecosystems


@pytest.mark.parametrize(("paths", "logs", "expected"), [
    (["pyproject.toml"], "", ["python"]),
    ([], "ModuleNotFoundError: No module named app", ["python"]),
    (["package.json"], "npm error EUSAGE", ["javascript"]),
    (["App.csproj"], "", ["dotnet"]),
    ([], "error NU1301: Unable to load service index", ["dotnet"]),
    (["pom.xml"], "", ["java"]),
    (["Cargo.toml"], "cargo build failed", []),
    (["build.gradle"], "Gradle failed", []),
])
def test_detects_only_supported_ecosystems(paths, logs, expected):
    assert detect_ecosystems(paths, logs) == expected
