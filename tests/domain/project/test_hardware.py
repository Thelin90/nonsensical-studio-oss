from nonsensical_studio.domain.project.hardware import loader_settings, pick_device, precision, threads


def test_pick_device_prefers_override_then_cuda_then_mps_then_cpu() -> None:
    assert pick_device({"STUDIO_DEVICE": "cuda:1"}, True, True) == "cuda:1"
    assert pick_device({}, True, True) == "cuda"
    assert pick_device({}, False, True) == "mps"
    assert pick_device({}, False, False) == "cpu"


def test_precision_per_device() -> None:
    assert precision("cuda", True) == "bfloat16"
    assert precision("cuda:0", False) == "float16"
    assert precision("mps", False) == "float16"
    assert precision("cpu", True) == "float32"


def test_loader_settings_per_platform_and_override() -> None:
    assert loader_settings({}, "mps", True, 12, 32) == {"batch_size": 32, "num_workers": 0, "pin_memory": False}
    assert loader_settings({}, "cuda", False, 16, 32) == {"batch_size": 32, "num_workers": 4, "pin_memory": True}
    env = {"STUDIO_BATCH": "8", "STUDIO_LOADER_WORKERS": "2"}
    assert loader_settings(env, "cpu", False, 2, 32) == {"batch_size": 8, "num_workers": 2, "pin_memory": False}
    assert threads({}, 1) == 1 and threads({"STUDIO_THREADS": "6"}, 2) == 6
