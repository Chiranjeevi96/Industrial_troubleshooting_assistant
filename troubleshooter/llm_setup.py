"""Choose which language models may write answers in this run, best first."""

from pathlib import Path

from troubleshooter.answers import FallbackLLM
from troubleshooter.gemini_llm import ENV_FILE, load_gemini


def load_llm(allow_online: bool = True, env_file: Path = ENV_FILE) -> FallbackLLM | None:
    """The models allowed and set up on this machine, or None when there are none.

    Online models are used only when allow_online is True. The engineer turns it off at
    a site that does not allow fault details to leave the site. A model that runs on the
    laptop itself (the planned offline upgrade in the README) will be added after them,
    so it answers whenever the online model cannot.
    """
    llms = []
    if allow_online and (gemini := load_gemini(env_file)) is not None:
        llms.append(gemini)
    return FallbackLLM(llms) if llms else None
