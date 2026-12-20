"""Tests for the results-file helper in src/common.py."""
import json

import numpy as np

from common import save_results


def test_save_results_keeps_other_sections(tmp_path):
    path = tmp_path / "results.json"
    save_results("overlap", {"a": 1}, path)
    save_results("optimizer", {"b": 2}, path)
    save_results("overlap", {"a": 3}, path)
    assert json.loads(path.read_text()) == {"overlap": {"a": 3}, "optimizer": {"b": 2}}


def test_save_results_converts_numpy_types(tmp_path):
    path = tmp_path / "results.json"
    save_results("s", {"n": np.int64(5), "x": np.float64(1.5), "ok": np.bool_(True),
                       "arr": np.array([1, 2]), "nested": {1: [np.float32(0.5)]}}, path)
    assert json.loads(path.read_text())["s"] == {"n": 5, "x": 1.5, "ok": True, "arr": [1, 2], "nested": {"1": [0.5]}}
