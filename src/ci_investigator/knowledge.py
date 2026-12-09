import re


def detect_ecosystems(paths: list[str], logs: str) -> list[str]:
    names = {path.lower().rsplit("/", 1)[-1] for path in paths}
    text = logs.lower()
    detected = []
    if names & {"pyproject.toml", "requirements.txt", "setup.py", "pytest.ini"} or re.search(r"\bpytest\b|modulenotfounderror", text):
        detected.append("python")
    if "package.json" in names or re.search(r"\bnpm (?:err|error|ci|test|run)\b|npm_err", text):
        detected.append("javascript")
    if any(n.endswith((".csproj", ".sln", ".fsproj", ".slnx")) for n in names) or re.search(r"\bdotnet\b|error (?:cs|nu|msb)\d+", text):
        detected.append("dotnet")
    if "pom.xml" in names or re.search(r"\bmaven\b|maven-surefire-plugin", text):
        detected.append("java")
    return detected
