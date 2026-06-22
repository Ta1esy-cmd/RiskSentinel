"""Cyberbullying detection engine package.

Keep exports lazy so deterministic rule modules can be imported in offline demo
mode without importing the LLM-backed engine and the OpenAI SDK.
"""

__all__ = [
    "CyberbullyingDetectionEngine",
    "level1_target_detect",
    "level2_dictionary_check",
    "level3_context_check",
    "level4_cumulative_calibrate",
]


def __getattr__(name):
    if name == "CyberbullyingDetectionEngine":
        from RiskDetectionEngine.engines.cyberbullying.engine import CyberbullyingDetectionEngine
        return CyberbullyingDetectionEngine
    if name == "level1_target_detect":
        from RiskDetectionEngine.engines.cyberbullying.target_detect import level1_target_detect
        return level1_target_detect
    if name == "level2_dictionary_check":
        from RiskDetectionEngine.engines.cyberbullying.dictionary import level2_dictionary_check
        return level2_dictionary_check
    if name == "level3_context_check":
        from RiskDetectionEngine.engines.cyberbullying.context_check import level3_context_check
        return level3_context_check
    if name == "level4_cumulative_calibrate":
        from RiskDetectionEngine.engines.cyberbullying.cumulative import level4_cumulative_calibrate
        return level4_cumulative_calibrate
    raise AttributeError(name)
