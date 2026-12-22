"""The house as a pipeline stage (emkay-bootable#15, docs/hybrid.md).

A hybrid Emkay runs a small ovos-core with a few skills of its own (the
screensaver, the house's buttons, the clock); everything else is asked in
the house. This stage matches every sentence that reaches it – it is last –
and ovos-core emits `emkay.house.ask` with the sentence; emkay-house (the
bridge to the house) sends it up over HiveMind and says the handler is done,
so ovos-core never plays its "I don't understand" sound while the house
answers.
"""
from typing import List, Optional

from ovos_bus_client.message import Message
from ovos_plugin_manager.templates.pipeline import IntentHandlerMatch, PipelinePlugin

ASK = "emkay.house.ask"
SKILL_ID = "emkay-house.emkay"


class HousePipeline(PipelinePlugin):
    def match(self, utterances: List[str], lang: str, message: Message) -> Optional[IntentHandlerMatch]:
        if not utterances:
            return None
        return IntentHandlerMatch(match_type=ASK, match_data={"utterances": list(utterances), "lang": lang},
                                  skill_id=SKILL_ID, utterance=utterances[0], lang=lang)
