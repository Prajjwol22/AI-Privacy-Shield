import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from privacyshield.documents import _configure_worker, _windows_limits
from privacyshield import selfcheck
from privacyshield.engine import RulesOnly


class PlatformChecks(unittest.TestCase):
    def api(self):
        api = Mock(JOB_OBJECT_LIMIT_PROCESS_MEMORY=256, JOB_OBJECT_LIMIT_PROCESS_TIME=2)
        api.QueryInformationJobObject.return_value = {"BasicLimitInformation": {"LimitFlags": 1}}
        return api

    def test_windows_limits_before_assignment(self):
        api = self.api()
        proc = object()
        job = _windows_limits(api, proc)
        self.assertRegex(api.CreateJobObject.call_args.args[1], r"^PrivacyShield-[0-9a-f]{32}$")
        info = api.SetInformationJobObject.call_args.args[2]
        self.assertEqual(info["ProcessMemoryLimit"], 768 * 1024**2)
        self.assertEqual(info["BasicLimitInformation"]["PerProcessUserTimeLimit"], 150_000_000)
        self.assertEqual(info["BasicLimitInformation"]["LimitFlags"], 259)
        api.AssignProcessToJobObject.assert_called_once_with(job, proc)

    def test_no_unlimited_fallback(self):
        for call in ("CreateJobObject", "SetInformationJobObject", "AssignProcessToJobObject"):
            api = self.api()
            getattr(api, call).side_effect = OSError()
            with patch.object(sys, "platform", "win32"), patch.dict(
                sys.modules, win32api=Mock(), win32job=api, resource=None
            ), self.assertRaises(OSError):
                _configure_worker()

    def test_real_worker_limits_in_subprocess(self):
        # Isolate limits from the test runner, and fail with a useful diagnostic
        # before any document is read if a native API rejects the configuration.
        code = """
from privacyshield.documents import _configure_worker
import sys
guard = _configure_worker()
if sys.platform == "win32":
    import win32job
    info = win32job.QueryInformationJobObject(guard, win32job.JobObjectExtendedLimitInformation)
    basic = info["BasicLimitInformation"]
    assert basic["LimitFlags"] & win32job.JOB_OBJECT_LIMIT_PROCESS_TIME
    assert basic["LimitFlags"] & win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
    assert info["ProcessMemoryLimit"] == 768 * 1024**2
    assert basic["PerProcessUserTimeLimit"] == 150_000_000
else:
    import resource
    assert resource.getrlimit(resource.RLIMIT_CPU)[0] <= 15
    if sys.platform != "darwin":
        assert guard and resource.getrlimit(resource.RLIMIT_AS)[0] <= 768 * 1024**2
"""
        subprocess.run([sys.executable, "-c", code], check=True, timeout=15)

    def test_installer_check(self):
        with patch.object(selfcheck, "model_for_mode", return_value=RulesOnly()):
            selfcheck.main()

    def test_installer_rejects_unmasked_output(self):
        with patch.object(selfcheck, "model_for_mode", return_value=RulesOnly()), patch.object(
            selfcheck, "scan", return_value={"preview": "Taylor Young dummy-test-only", "mapping": {}}
        ), self.assertRaises(SystemExit):
            selfcheck.main()
