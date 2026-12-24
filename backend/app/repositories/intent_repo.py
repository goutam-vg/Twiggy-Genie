"""Read-only repository for accessing the official 40 evaluation intents."""

from pathlib import Path
from typing import List, Optional

from ..database.seeder import load_intents
from ..models import EvalIntent


class IntentRepository:
    """Provides typed access to the official `intents.json` evaluation suite."""

    def __init__(self, dataset_dir: Optional[Path] = None) -> None:
        self._dataset_dir = dataset_dir

    def list_all(self) -> List[EvalIntent]:
        """Return all 40 validated evaluation intents."""
        return load_intents(self._dataset_dir)

    def get_by_id(self, intent_id: int) -> Optional[EvalIntent]:
        """Return a single evaluation intent by integer ID (1-40)."""
        for intent in self.list_all():
            if intent.id == intent_id:
                return intent
        return None
