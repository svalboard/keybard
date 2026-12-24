"""The overlay keeps its per-pixel alpha: where Chromium's GPU compositor paints the
transparent window opaque, compositing runs in software (Windows fully; on Linux the GPU
stays on for WebGL so the pointing devices keep moving smoothly)."""
import os
import sys
import unittest
from unittest import mock

try:
    import keybard_host.__main__ as host
    AVAILABLE = True
except ImportError:
    AVAILABLE = False


@unittest.skipUnless(AVAILABLE and sys.platform == 'win32', 'Windows only')
class RenderingFlagsTest(unittest.TestCase):
    def test_chromium_runs_without_the_gpu_on_windows(self):
        flags = os.environ.get('QTWEBENGINE_CHROMIUM_FLAGS', '').split()
        for flag in host.WINDOWS_CHROMIUM_FLAGS:
            self.assertEqual(flags.count(flag), 1, flag)


@unittest.skipUnless(AVAILABLE and sys.platform.startswith('linux'), 'Linux only')
class LinuxRenderingFlagsTest(unittest.TestCase):
    def test_compositing_flags_applied_on_linux(self):
        flags = os.environ.get('QTWEBENGINE_CHROMIUM_FLAGS', '').split()
        for flag in host.LINUX_CHROMIUM_FLAGS:
            self.assertEqual(flags.count(flag), 1, flag)


@unittest.skipUnless(AVAILABLE, 'needs the host importable')
class MergeChromiumFlagsTest(unittest.TestCase):
    def test_keeps_an_existing_value_and_adds_the_rest_once(self):
        with mock.patch.dict(os.environ, {'QTWEBENGINE_CHROMIUM_FLAGS': '--disable-gpu --foo=1'}):
            host.merge_chromium_flags(('--disable-gpu', '--bar=2'))
            self.assertEqual(os.environ['QTWEBENGINE_CHROMIUM_FLAGS'],
                             '--disable-gpu --foo=1 --bar=2')

    def test_sets_the_variable_when_absent(self):
        env = dict(os.environ)
        env.pop('QTWEBENGINE_CHROMIUM_FLAGS', None)
        with mock.patch.dict(os.environ, env, clear=True):
            host.merge_chromium_flags(('--one',))
            self.assertEqual(os.environ['QTWEBENGINE_CHROMIUM_FLAGS'], '--one')


if __name__ == '__main__':
    unittest.main()
