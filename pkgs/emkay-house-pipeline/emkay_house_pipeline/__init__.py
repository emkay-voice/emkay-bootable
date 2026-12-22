"""The house as a pipeline stage (emkay-bootable#15, docs/hybrid.md).

A hybrid Emkay runs a small ovos-core with a few skills of its own (the
screensaver, the house's buttons, the clock); everything else is asked in
the house. The device's pipeline is

    stop · the house, when it waits for an answer · converse ·
    the device skills (padatious, adapt) · the house

- ``emkay-house-pipeline-high`` matches only while the house waits for an
  answer to its own question ("is it 3?"): then the answer goes to the house,
  never to a device skill. It asks the bridge (emkay-house), which knows.
- ``emkay-house-pipeline-low`` (and the plain id) matches every sentence that
  reaches it – it is last.

Either way ovos-core emits ``emkay.house.ask`` with the sentence; the bridge
sends it up over HiveMind and says the handler is done, so ovos-core never
plays its "I don't understand" sound while the house answers.
"""
from typing import List, Optional

from ovos_bus_client.message import Message
from ovos_plugin_manager.templates.pipeline import ConfidenceMatcherPipeline, IntentHandlerMatch

ASK = "emkay.house.ask"
WAITING = "emkay.house.waiting"     # the bridge answers {"waiting": bool}
SKILL_ID = "emkay-house.emkay"


class HousePipeline(ConfidenceMatcherPipeline):
    def _ask(self, utterances: List[str], lang: str) -> Optional[IntentHandlerMatch]:
        if not utterances:
            return None
        return IntentHandlerMatch(match_type=ASK, match_data={"utterances": list(utterances), "lang": lang},
                                  skill_id=SKILL_ID, utterance=utterances[0], lang=lang)

    def match_high(self, utterances: List[str], lang: str, message: Message) -> Optional[IntentHandlerMatch]:
        """Only while the house waits for an answer to its own question."""
        try:
            got = self.bus.wait_for_response(message.forward(WAITING), timeout=0.5)
        except Exception:  # noqa: BLE001 - no bridge, no house waiting
            return None
        if got and (got.data or {}).get("waiting"):
            return self._ask(utterances, lang)
        return None

    def match_medium(self, utterances: List[str], lang: str, message: Message) -> Optional[IntentHandlerMatch]:
        return None

    def match_low(self, utterances: List[str], lang: str, message: Message) -> Optional[IntentHandlerMatch]:
        """Everything the device's own skills didn't take."""
        return self._ask(utterances, lang)
