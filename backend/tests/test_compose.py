import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_compose_stack_binds_api_and_leaves_gemini_key_empty():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "GEMINI_API_KEY=" in {line.strip() for line in example.splitlines()}

    result = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    config = json.loads(result.stdout)
    services = config["services"]
    assert {"postgres", "api", "worker", "web"} <= set(services)

    api_command = services["api"]["command"]
    rendered = api_command if isinstance(api_command, str) else " ".join(api_command)
    assert "0.0.0.0" in rendered

    volume_names = set(config["volumes"])
    assert {"pgdata", "audio"} <= volume_names

    api_mounts = json.dumps(services["api"]["volumes"])
    assert "/data/audio" in api_mounts
