"""Behavioral regressions for blue/green rollback failure paths.

The suite runs the real rollback script against fake docker/curl commands so it
can prove that the active container is retained when health, convergence,
reload, or external verification fails. It never touches a real Docker daemon.
"""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ACTIVE_SHA = "a" * 40
TARGET_SHA = "b" * 40

FAKE_SUDO = """#!/usr/bin/env bash
exec "$@"
"""

FAKE_DOCKER = r"""#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >> "$MOCK_LOG"
case "$1" in
  image)
    if [ "$2" = inspect ]; then
      if [[ "$*" == *Labels* ]]; then
        printf '%s\n' "${MOCK_IMAGE_SHA-$MOCK_TARGET_SHA}"
      else
        printf 'GPI_GIT_SHA=%s\n' "${MOCK_ENV_SHA-$MOCK_TARGET_SHA}"
      fi
    fi
    ;;
  exec)
    if [ "$2" = global_publisher_blue ] && [ "$3" = printenv ]; then
      printf '%s\n' "$MOCK_ACTIVE_SHA"
    elif [ "$2" = global_journal_router ]; then
      if [ "${MOCK_RELOAD_FAIL:-0}" = 1 ]; then
        exit 1
      fi
      if [ "${MOCK_TARGET_HEALTH:-1}" = 1 ]; then
        printf '{"status":"ok","git_sha":"%s"}\n' "$MOCK_TARGET_SHA"
      else
        printf '{"status":"error"}\n'
        exit 1
      fi
    fi
    ;;
  compose|stop|rm|logs|images)
    ;;
  *)
    echo "unexpected docker command: $*" >&2
    exit 2
    ;;
esac
"""

FAKE_CURL = r"""#!/usr/bin/env bash
set -euo pipefail
url="${@: -1}"
printf '%s\n' "curl $url" >> "$MOCK_LOG"
if [ "$url" = https://external.test/api/health ]; then
  if [ "${MOCK_EXTERNAL_FAIL:-0}" = 1 ]; then
    exit 22
  fi
  printf '{"status":"ok"}\n'
  exit 0
fi
if [ "$url" = http://127.0.0.1:8000/api/bootstrap ]; then
  if [ "${MOCK_BOOTSTRAP_FAIL:-0}" = 1 ]; then
    exit 22
  fi
  printf '{}\n'
  exit 0
fi
if [[ "$url" != *"/api/health" ]]; then
  exit 2
fi
if [ "${MOCK_NO_CONVERGE:-0}" = 1 ]; then
  printf '{"status":"ok","slot":"publisher-blue","git_sha":"%s"}\n' "$MOCK_ACTIVE_SHA"
  exit 0
fi
if grep -q publisher-green "$MOCK_PROJECT/deploy-state/router/active_upstream.inc"; then
  printf '{"status":"ok","slot":"publisher-green","git_sha":"%s"}\n' "$MOCK_TARGET_SHA"
else
  printf '{"status":"ok","slot":"publisher-blue","git_sha":"%s"}\n' "$MOCK_ACTIVE_SHA"
fi
"""

FAKE_SLEEP = "#!/usr/bin/env bash\nexit 0\n"


def run_case(**overrides):
    tmp = Path(tempfile.mkdtemp(prefix="gji-rollback-test-"))
    try:
        (tmp / "scripts").mkdir()
        (tmp / "bin").mkdir()
        (tmp / "deploy-state/router").mkdir(parents=True)
        (tmp / "data/router").mkdir(parents=True)
        shutil.copy2(PROJECT_ROOT / "scripts/rollback_bluegreen.sh", tmp / "scripts/rollback_bluegreen.sh")
        (tmp / "scripts/rollback_bluegreen.sh").chmod(0o755)
        (tmp / "deploy-state/router/active_upstream.inc").write_text('set $active_backend "publisher-blue";\n')
        (tmp / "data/router/active_upstream.inc").write_text('set $active_backend "publisher-blue";\n')
        (tmp / "deploy-state/router/slot_tags.env").write_text(
            f"BLUE_IMAGE=global-journal-intel:active\nGREEN_IMAGE=global-journal-intel:old\nPREV_IMAGE=global-journal-intel:target\n"
        )
        for name, content in {
            "sudo": FAKE_SUDO,
            "docker": FAKE_DOCKER,
            "curl": FAKE_CURL,
            "sleep": FAKE_SLEEP,
        }.items():
            path = tmp / "bin" / name
            path.write_text(content)
            path.chmod(0o755)
        log = tmp / "commands.log"
        log.touch()
        env = os.environ.copy()
        env.update({
            "PATH": str(tmp / "bin") + os.pathsep + env["PATH"],
            "GJI_LOCK_HELD": "1",
            "EXTERNAL_HEALTH_URL": "https://external.test/api/health",
            "MOCK_PROJECT": str(tmp),
            "MOCK_LOG": str(log),
            "MOCK_ACTIVE_SHA": ACTIVE_SHA,
            "MOCK_TARGET_SHA": TARGET_SHA,
        })
        env.update({key: str(value) for key, value in overrides.items()})
        result = subprocess.run(
            ["bash", str(tmp / "scripts/rollback_bluegreen.sh")],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        commands = log.read_text()
        upstream = (tmp / "deploy-state/router/active_upstream.inc").read_text()
        assert (tmp / "data/router/active_upstream.inc").read_text() == upstream, "legacy router mount must stay synchronized during migration"
        return result, commands, upstream
    finally:
        shutil.rmtree(tmp)


def assert_active_retained(result, commands, upstream):
    assert result.returncode != 0, result.stdout + result.stderr
    assert "publisher-blue" in upstream, upstream
    assert "stop -t 15 global_publisher_blue" not in commands, commands
    assert "rm global_publisher_blue" not in commands, commands


def main():
    deploy_source = (PROJECT_ROOT / "scripts/zero_downtime_deploy.sh").read_text()
    assert deploy_source.index('CANDIDATE_SHA=$(image_git_sha "$NEW_IMAGE")') < deploy_source.index('BACKUP_OUTPUT=')
    assert '[ "$CANDIDATE_SHA" != "$NEW_SHA" ]' in deploy_source

    # An image without a revision label or SHA environment must fail before
    # compose or any router mutation.
    result, commands, upstream = run_case(MOCK_IMAGE_SHA="", MOCK_ENV_SHA="")
    assert_active_retained(result, commands, upstream)
    assert "compose" not in commands and "nginx -s reload" not in commands, commands

    # Target health failure: never switch and never stop the active slot.
    result, commands, upstream = run_case(MOCK_TARGET_HEALTH=0)
    assert_active_retained(result, commands, upstream)
    assert "stop -t 10 global_publisher_green" in commands

    # Router convergence failure: restore blue and retain it.
    result, commands, upstream = run_case(MOCK_NO_CONVERGE=1)
    assert_active_retained(result, commands, upstream)
    assert "stop -t 10 global_publisher_green" in commands

    # Bootstrap failure after convergence: restore blue and retain it.
    result, commands, upstream = run_case(MOCK_BOOTSTRAP_FAIL=1)
    assert_active_retained(result, commands, upstream)

    # Reload failure after convergence: restore blue, but retain green if the
    # restoring reload also fails because traffic may still point at green.
    result, commands, upstream = run_case(MOCK_RELOAD_FAIL=1)
    assert result.returncode != 0, result.stdout + result.stderr
    assert "publisher-blue" in upstream, upstream
    assert "stop -t 15 global_publisher_blue" not in commands, commands
    assert "rm global_publisher_blue" not in commands, commands

    # External verification failure: new slot may be active, but keep blue warm.
    result, commands, upstream = run_case(MOCK_EXTERNAL_FAIL=1)
    assert result.returncode != 0, result.stdout + result.stderr
    assert "publisher-green" in upstream, upstream
    assert "stop -t 15 global_publisher_blue" not in commands, commands

    # Successful rollback: exact target is active before blue is retired.
    result, commands, upstream = run_case()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "publisher-green" in upstream, upstream
    assert "stop -t 15 global_publisher_blue" in commands
    assert commands.index("nginx -s reload") < commands.index("stop -t 15 global_publisher_blue")

    print("deployment rollback safety tests passed")


if __name__ == "__main__":
    main()
