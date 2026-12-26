from nonsensical_studio.adapters.animation.worker_profile import Lazy, Memory, Profiler, swap_used_gb, swapouts_gb


def test_swap_and_swapouts_parse_the_mac_tools_output() -> None:
    assert swap_used_gb("total = 2048.00M  used = 1536.00M  free = 512.00M  (encrypted)") == 1.5
    assert swap_used_gb("total = 20.00G  used = 14.00G  free = 6.00G") == 14.0
    vm_stat = "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nSwapouts:                   131072.\n"
    assert swapouts_gb(vm_stat) == 2.0
    assert swap_used_gb("") is None and swapouts_gb("") is None


def test_profiler_leaves_a_phase_inside_a_step_out_of_that_step() -> None:
    now = iter([0.0, 10.0, 12.0, 15.0, 30.0, 40.0, 40.0, 41.0]).__next__
    prof = Profiler(clock=now)
    prof.start_steps()  # 0
    prof.step()  # 10 -> step 10
    with prof.phase("load_expert_2"):  # 12 .. 15
        pass
    prof.step()  # 30 -> 20 minus 3 loading
    prof.end_steps()  # 40 -> decode 10
    with prof.phase("export"):  # 40 .. 41
        pass
    assert prof.steps == [10.0, 17.0]
    assert prof.phases == {"load_expert_2": 3.0, "decode": 10.0, "export": 1.0}
    assert prof.result(error="OOM")["error"] == "OOM"


def test_memory_keeps_start_peak_end_and_swapped_out() -> None:
    samples = iter([{"swap_gb": 1.0, "swapouts_gb": 5.0, "mps_gb": None}, {"swap_gb": 9.0, "swapouts_gb": 7.0,
                    "mps_gb": 12.0}, {"swap_gb": 3.0, "swapouts_gb": 8.5, "mps_gb": 2.0}])  # fmt: skip
    memory = Memory(sample=samples.__next__)
    memory._take()
    assert memory.finish() == {"swap_start_gb": 1.0, "swap_peak_gb": 9.0, "swap_end_gb": 3.0,
                               "swapped_out_gb": 3.5, "mps_peak_gb": 12.0}  # fmt: skip


class Expert:
    config = "low-noise config"

    def __call__(self, x: int) -> int:
        return x + 1


def test_lazy_loads_once_on_first_use_and_ignores_private_probes() -> None:
    loads: list[int] = []
    lazy = Lazy(lambda: loads.append(1) or Expert())
    assert not hasattr(lazy, "_reset_stateful_cache") and not loads  # the pipeline's hasattr probes load nothing
    assert lazy(1) == 2 and lazy.config == "low-noise config" and lazy(2) == 3
    assert loads == [1] and lazy.loaded
