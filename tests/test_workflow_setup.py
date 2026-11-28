from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / ".github" / "workflows" / "main.yml").read_text(encoding="utf-8")
AGENT = (ROOT / ".github" / "workflows" / "agent.yml").read_text(encoding="utf-8")


class WorkflowSetupTests(unittest.TestCase):
    def test_main_python_dependencies_are_centralized_and_cached(self):
        requirements = (ROOT / ".github" / "requirements-main.txt").read_text(encoding="utf-8")
        self.assertIn("cache: pip", MAIN)
        self.assertIn("cache-dependency-path: .github/requirements-main.txt", MAIN)
        self.assertIn(
            "python -m pip install --quiet --disable-pip-version-check --no-input "
            "-r .github/requirements-main.txt",
            MAIN,
        )
        self.assertIn("PyYAML", requirements)
        self.assertIn("reportlab", requirements)
        self.assertNotIn("pip install --upgrade", MAIN)
        self.assertNotIn("pip install --quiet PyYAML reportlab", MAIN)

    def test_main_reuses_lockfile_keyed_renderer_and_browser_caches(self):
        self.assertIn("cache: npm", MAIN)
        self.assertIn("tools/video_renderer/package-lock.json", MAIN)
        self.assertIn("tools/rbxm_importer/package-lock.json", MAIN)
        self.assertIn("path: ~/.cache/ms-playwright", MAIN)
        self.assertIn("hashFiles('tools/video_renderer/package-lock.json')", MAIN)
        self.assertIn("npx playwright install chromium", MAIN)
        self.assertIn("npx playwright install-deps chromium", MAIN)

    def test_renderer_smokes_run_once_in_the_pre_model_suite(self):
        renderer_install_start = MAIN.index("- name: Install headless Three.js renderer and Chromium")
        renderer_install_end = MAIN.index("- name: Save Playwright Chromium cache", renderer_install_start)
        renderer_install = MAIN[renderer_install_start:renderer_install_end]
        self.assertNotIn("npm run test:", renderer_install)

        suite_start = MAIN.index("- name: Run the whole test suite before spending a model call")
        suite_end = MAIN.index("- name: Reclaim runner disk space for the selected model", suite_start)
        suite = MAIN[suite_start:suite_end]
        for script in (
            "test:avatar-rig", "test:avatar-rigid", "test:actor-motion", "test:avatar-obj",
            "test:avatar-glb", "test:physics", "test:camera", "test:face",
            "test:caption-overlay", "test:projection", "test:render-audit",
            "test:page-template", "test:part-colour", "test:lighting",
            "test:time-of-day", "test:map-features", "test:module-resolution",
        ):
            occurrences = re.findall(rf"^\s*npm run {re.escape(script)}(?=\s|\))", MAIN, re.MULTILINE)
            self.assertEqual(len(occurrences), 1, script)
            self.assertIn(f"npm run {script}", suite)
        self.assertEqual(MAIN.count("node tools/rbxm_importer/test_rbxm.mjs"), 1)
        self.assertIn("node tools/rbxm_importer/animation_assets_smoke_test.mjs", suite)
        self.assertNotIn("python -m pip install", suite)
        self.assertLess(MAIN.index("Preflight: prove every tool"), suite_start)
        self.assertLess(suite_start, MAIN.index("Download the selected AI model"))

    def test_main_skips_apt_update_when_required_tools_are_preinstalled(self):
        install = MAIN[MAIN.index("- name: Install AI, research"):MAIN.index("- name: Set up Node")]
        self.assertIn("command -v \"$command_name\"", install)
        self.assertIn(r"if ((${#missing_packages[@]})); then", install)
        self.assertIn("sudo apt-get update -qq", install)

    def test_agent_dependency_install_is_cached_and_has_no_repeated_fallbacks(self):
        requirements = (ROOT / ".github" / "requirements-agent.txt").read_text(encoding="utf-8")
        self.assertIn("actions/cache/restore@v4", AGENT)
        self.assertIn("actions/cache/save@v4", AGENT)
        self.assertIn("hashFiles('.github/requirements-agent.txt')", AGENT)
        self.assertIn("-r .github/requirements-agent.txt", AGENT)
        self.assertEqual(AGENT.count("python3 -m pip install"), 1)
        self.assertNotIn("pip install --upgrade", AGENT)
        self.assertNotIn("|| python3 -m pip install", AGENT)
        for package in ("ddgs", "pillow", "reportlab", "PyYAML", "cryptography"):
            self.assertIn(package, requirements)
        self.assertIn("never cache or substitute the selected Ollama model", AGENT)


if __name__ == "__main__":
    unittest.main()
